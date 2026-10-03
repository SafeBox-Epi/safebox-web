from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..models import Device, Inspection, utcnow
from ..schemas import DeviceOut
from ..security import require_admin, require_device, require_admin_or_device
from ..services.mqtt import publish
from ..services import preview

router = APIRouter(prefix="/api/devices", tags=["devices"])


class HeartbeatInput(BaseModel):
    name: str | None = None
    preview_supported: bool = False


def device_view(device: Device) -> dict:
    seen = device.last_seen
    if seen is not None and seen.tzinfo is None:
        seen = seen.replace(tzinfo=timezone.utc)
    online = seen is not None and (datetime.now(timezone.utc) - seen).total_seconds() <= settings.device_online_seconds
    result = DeviceOut.model_validate(device).model_dump(mode="json")
    result["status"] = "online" if online else "offline"
    result["preview_supported"] = preview.capability(device.device_id)
    return result


@router.get("", dependencies=[Depends(require_admin)])
def list_devices(db: Session = Depends(get_db)):
    return [device_view(d) for d in db.scalars(select(Device).order_by(Device.device_id)).all()]


@router.get("/{device_id}", dependencies=[Depends(require_admin)])
def get_device(device_id: str, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id))
    if device is None:
        raise HTTPException(404, "Dispositivo não encontrado")
    return device_view(device)


@router.post("/{device_id}/heartbeat", dependencies=[Depends(require_device)])
def heartbeat(device_id: str, body: HeartbeatInput | None = None, db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.device_id == device_id))
    if device is None:
        device = Device(device_id=device_id, name=body.name if body and body.name else device_id)
        db.add(device)
    elif body and body.name:
        device.name = body.name
    preview.capability(device_id, body.preview_supported if body else False)
    device.last_seen = utcnow()
    device.status = "online"
    db.commit()
    db.refresh(device)
    publish(f"safebox/{device_id}/status", {"device_id": device_id, "status": "online"})
    return device_view(device)


@router.get("/{device_id}/active-inspection", dependencies=[Depends(require_admin_or_device)])
def active_inspection(device_id: str, db: Session = Depends(get_db)):
    """Recover an interrupted device cycle, including a lost POST response."""
    from .inspections import inspection_query, inspection_view

    device = db.scalar(select(Device).where(Device.device_id == device_id))
    if device is None:
        raise HTTPException(404, "Dispositivo não encontrado")
    inspection = db.scalar(inspection_query().where(
        Inspection.device_id == device.id,
        Inspection.status.in_(("pending", "processing")),
    ))
    return inspection_view(inspection) if inspection else None
