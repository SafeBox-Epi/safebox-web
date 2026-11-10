from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Device, Inspection
from ..security import require_admin, require_device
from ..services import preview
from ..services.image import read_jpeg_request
from .devices import device_view

router = APIRouter(prefix="/api/devices", tags=["preview"])


@router.post("/{device_id}/preview", dependencies=[Depends(require_admin)])
def start_preview(device_id: str, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id))
    if device is None:
        raise HTTPException(404, "Dispositivo não encontrado")
    if device_view(device)["status"] != "online":
        raise HTTPException(409, "Estação offline. Confira a alimentação e o Wi-Fi.")
    if not preview.capability(device_id):
        raise HTTPException(409, "Prévia indisponível nesta estação: aguarde o próximo heartbeat (até 30 s), confira CAMERA_ENABLED no firmware ou atualize-o.")
    active = db.scalar(select(Inspection.id).where(
        Inspection.device_id == device.id, Inspection.status.in_(("pending", "processing"))))
    if active:
        raise HTTPException(409, "Conclua a inspeção em andamento antes de abrir a prévia.")
    return preview.start(device_id)


@router.delete("/{device_id}/preview/{session_id}", status_code=204,
               dependencies=[Depends(require_admin)])
def stop_preview(device_id: str, session_id: str):
    preview.stop(device_id, session_id)


@router.get("/{device_id}/preview-command", dependencies=[Depends(require_device)])
def preview_command(device_id: str):
    return preview.command(device_id)


@router.post("/{device_id}/preview/{session_id}/frame", dependencies=[Depends(require_device)])
async def upload_frame(device_id: str, session_id: str, request: Request):
    preview.frame(device_id, session_id)  # Reject expired sessions before reading bytes.
    image = await read_jpeg_request(request)
    if len(image) > 512 * 1024:
        raise HTTPException(413, "Prévia limitada a 512 KiB por imagem")
    preview.put_frame(device_id, session_id, image)
    return {"accepted": True}


@router.get("/{device_id}/preview/{session_id}/frame", dependencies=[Depends(require_admin)])
def get_frame(device_id: str, session_id: str):
    image = preview.frame(device_id, session_id)
    return Response(content=image, status_code=200 if image else 204,
                    media_type="image/jpeg" if image else None,
                    headers={"Cache-Control": "no-store"})


@router.delete("/{device_id}/preview-command", dependencies=[Depends(require_device)])
def device_stop_preview(device_id: str):
    preview.stop(device_id)
    return {"stopped": True}
