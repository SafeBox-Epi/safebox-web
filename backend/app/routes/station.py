"""Authenticated prototype station sessions; NFC input is manual for now."""
from threading import RLock
from time import monotonic
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..database import get_db
from ..models import Device, Employee, Inspection
from ..schemas import normalize_nfc
from ..security import require_admin, require_device
from ..services import preview
from ..services.inspection import applicable_rule
from .devices import device_view
from .inspections import find_inspection, inspection_view

router = APIRouter(prefix='/api/station', tags=['station'])
_sessions = {}
_lock = RLock()

class Start(BaseModel):
    device_id: str = Field(min_length=1, max_length=100)
    nfc_id: str = Field(min_length=1, max_length=100)

    @field_validator('nfc_id')
    @classmethod
    def canonical_nfc(cls, value: str) -> str:
        return normalize_nfc(value)

class Report(BaseModel):
    inspection_id: int = 0


def cleanup():
    for sid, item in list(_sessions.items()):
        if monotonic() > item['expires']:
            preview.stop(item['device_id'], item['preview_session_id'])
            del _sessions[sid]


def get_session(sid):
    cleanup()
    if sid not in _sessions:
        raise HTTPException(410, 'Sessão expirada. Aproxime o crachá novamente.')
    return _sessions[sid]


def view(item):
    return {k: v for k, v in item.items() if k != 'expires'}


@router.post('/sessions', dependencies=[Depends(require_admin)])
def start(body: Start, db: Session = Depends(get_db)):
    with _lock:
        cleanup()
        device = db.scalar(select(Device).where(Device.device_id == body.device_id))
        if not device or device_view(device)['status'] != 'online':
            raise HTTPException(409, 'Estação offline. Verifique o ESP e o Wi-Fi.')
        if not preview.capability(body.device_id):
            raise HTTPException(409, 'Prévia indisponível nesta estação: aguarde o próximo heartbeat (até 30 s), confira CAMERA_ENABLED no firmware ou atualize-o.')
        employee = db.scalar(select(Employee).where(Employee.nfc_id == body.nfc_id))
        if not employee:
            raise HTTPException(404, 'Crachá não cadastrado.')
        if not employee.active:
            raise HTTPException(409, 'Colaborador inativo.')
        rule = applicable_rule(db, employee)
        if not rule:
            raise HTTPException(409, 'Nenhuma regra de EPI cadastrada para este colaborador.')
        if any(s['device_id'] == body.device_id for s in _sessions.values()):
            raise HTTPException(409, 'Esta estação já tem uma sessão. Finalize-a ou aguarde até 120 segundos.')
        active = db.scalar(select(Inspection).where(Inspection.device_id == device.id, Inspection.status.in_(['pending', 'processing'])))
        if active and (active.employee_id != employee.id or active.status == 'processing'):
            raise HTTPException(409, 'Existe uma inspeção em andamento. Consulte o painel antes de tentar novamente.')
        live = preview.start(body.device_id)
        sid = uuid4().hex
        item = dict(session_id=sid, device_id=body.device_id, nfc_id=body.nfc_id,
                    employee_id=employee.id, employee_name=employee.name,
                    required_ppe=list(rule.required_ppe), preview_session_id=live['session_id'],
                    state='positioning', inspection_id=None, error=None, expires=monotonic()+120)
        _sessions[sid] = item
        return view(item)


@router.get('/sessions/{sid}', dependencies=[Depends(require_admin)])
def status(sid: str, db: Session = Depends(get_db)):
    with _lock:
        item = get_session(sid)
        result = view(item)
        if item['inspection_id']:
            result['inspection'] = inspection_view(find_inspection(db, item['inspection_id']))
        return result


@router.post('/sessions/{sid}/capture', dependencies=[Depends(require_admin)])
def capture(sid: str):
    with _lock:
        item = get_session(sid)
        if item['state'] != 'positioning':
            return view(item)  # Duplicate clicks cannot issue a second capture.
        if preview.frame(item['device_id'], item['preview_session_id']) is None:
            raise HTTPException(409, 'A câmera ainda não enviou uma imagem recente. Aguarde ou reinicie a sessão.')
        preview.stop(item['device_id'], item['preview_session_id'])
        item['state'] = 'requested'
        item['expires'] = monotonic()+120
        return view(item)


@router.delete('/sessions/{sid}', status_code=204, dependencies=[Depends(require_admin)])
def cancel(sid: str):
    with _lock:
        item = _sessions.pop(sid, None)
        if item:
            preview.stop(item['device_id'], item['preview_session_id'])


@router.post('/devices/{device_id}/claim', dependencies=[Depends(require_device)])
def claim(device_id: str):
    with _lock:
        cleanup()
        for item in _sessions.values():
            if item['device_id'] == device_id and item['state'] == 'requested':
                item['state'] = 'capturing'
                return {'session_id': item['session_id'], 'nfc_id': item['nfc_id']}
        return None


@router.post('/devices/{device_id}/sessions/{sid}/result', dependencies=[Depends(require_device)])
def report(device_id: str, sid: str, body: Report, db: Session = Depends(get_db)):
    with _lock:
        item = get_session(sid)
        if item['device_id'] != device_id:
            raise HTTPException(404, 'Sessão não encontrada para esta estação.')
        if item['state'] not in ('capturing', 'done', 'error'):
            raise HTTPException(409, 'Captura não solicitada.')
        if body.inspection_id:
            inspection = find_inspection(db, body.inspection_id)
            if inspection.device.device_id != device_id or inspection.employee_id != item['employee_id']:
                raise HTTPException(409, 'Inspeção não pertence à sessão.')
            item['inspection_id'] = inspection.id
            if inspection.status == 'pending':
                # The ESP created/resumed the inspection but the photo never reached the API.
                item['state'] = 'error'
                item['error'] = (f'A foto não chegou ao servidor; a inspeção #{inspection.id} continua pendente. '
                                 'Inicie novamente com o mesmo crachá para reenviar a foto.')
            else:
                item['state'] = 'done'
                item['error'] = None
        else:
            item['state'] = 'error'
            item['error'] = 'A captura ou o envio falhou. Confira a conexão e tente novamente.'
        return view(item)
