from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from ..database import get_db
from ..models import Device, Inspection
from ..schemas import DetectionOut, InspectionCreate, InspectionOut
from ..security import require_admin, require_admin_or_device, require_device_or_admin
from ..services.image import cleanup_images, read_jpeg_request
from ..services.inspection import create_inspection, expire_pending, process_inspection
from ..vision.factory import get_vision_provider
from ..vision.base import VisionProvider

router = APIRouter(prefix="/api/inspections", tags=["inspections"])


def inspection_query():
    return select(Inspection).options(
        selectinload(Inspection.employee), selectinload(Inspection.device), selectinload(Inspection.detections)
    )


def inspection_view(inspection: Inspection) -> InspectionOut:
    return InspectionOut(
        id=inspection.id, employee=inspection.employee, device=inspection.device,
        timestamp=inspection.timestamp, status=inspection.status,
        required_ppe=inspection.required_ppe, detected_ppe=inspection.detected_ppe,
        missing_ppe=inspection.missing_ppe, processing_time_ms=inspection.processing_time_ms,
        error=inspection.error,
        detections=[DetectionOut(label=d.label, confidence=d.confidence,
                                 bbox=(d.x1, d.y1, d.x2, d.y2)) for d in inspection.detections],
        annotated_image_url=f"/api/inspections/{inspection.id}/image/annotated" if inspection.annotated_image_path else None,
    )


def find_inspection(db: Session, inspection_id: int) -> Inspection:
    inspection = db.scalar(inspection_query().where(Inspection.id == inspection_id))
    if inspection is None:
        raise HTTPException(404, "Inspeção não encontrada")
    return inspection


@router.get("", response_model=list[InspectionOut], dependencies=[Depends(require_admin)])
def list_inspections(
    status: str | None = None, employee_id: int | None = None, device_id: str | None = None,
    date_from: date | None = None, date_to: date | None = None, db: Session = Depends(get_db),
):
    query = inspection_query().order_by(Inspection.timestamp.desc()).limit(500)
    if status:
        query = query.where(Inspection.status == status)
    if employee_id:
        query = query.where(Inspection.employee_id == employee_id)
    if device_id:
        query = query.join(Device).where(Device.device_id == device_id)
    if date_from:
        query = query.where(Inspection.timestamp >= date_from)
    if date_to:
        query = query.where(Inspection.timestamp < date.fromordinal(date_to.toordinal() + 1))
    return [inspection_view(i) for i in db.scalars(query).all()]


@router.get("/{inspection_id}", response_model=InspectionOut, dependencies=[Depends(require_admin_or_device)])
def get_inspection(inspection_id: int, db: Session = Depends(get_db)):
    inspection = find_inspection(db, inspection_id)
    expire_pending(db, inspection)
    return inspection_view(inspection)


@router.post("", status_code=201, dependencies=[Depends(require_device_or_admin)])
def add_inspection(body: InspectionCreate, db: Session = Depends(get_db),
                   provider: VisionProvider = Depends(get_vision_provider)):
    if body.station_session_id:
        from .station import create_for_session
        inspection = create_for_session(body.station_session_id, body.device_id, body.nfc_id, db, provider)
    else:
        inspection = create_inspection(db, body.device_id, body.nfc_id, provider)
    return {"inspection_id": inspection.id,
            "employee": {"id": inspection.employee.id, "name": inspection.employee.name},
            "required_ppe": inspection.required_ppe}


@router.post("/{inspection_id}/image", response_model=InspectionOut, dependencies=[Depends(require_device_or_admin)])
async def upload_image(
    inspection_id: int, request: Request, db: Session = Depends(get_db),
    provider: VisionProvider = Depends(get_vision_provider),
):
    inspection = await run_in_threadpool(find_inspection, db, inspection_id)
    if inspection.status != "pending":
        raise HTTPException(409, "Inspeção não está pendente")
    image = await read_jpeg_request(request)

    def inspect_image():
        processed = process_inspection(db, inspection, image, provider)
        return inspection_view(processed)

    return await run_in_threadpool(inspect_image)


@router.get("/{inspection_id}/image/annotated", dependencies=[Depends(require_admin_or_device)])
def annotated_image(inspection_id: int, db: Session = Depends(get_db)):
    inspection = find_inspection(db, inspection_id)
    cleanup_images()
    if not inspection.annotated_image_path or not Path(inspection.annotated_image_path).is_file():
        raise HTTPException(404, "Imagem anotada não disponível ou expirada")
    return FileResponse(inspection.annotated_image_path, media_type="image/jpeg")
