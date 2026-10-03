import time

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Detection, Device, Employee, Inspection, PPERule
from ..vision.base import VisionProvider
from .image import save_annotated
from .mqtt import publish
from . import preview


def applicable_rule(db: Session, employee: Employee) -> PPERule | None:
    rules = db.scalars(select(PPERule).where(
        (PPERule.role == employee.role) | (PPERule.role.is_(None)),
        (PPERule.sector == employee.sector) | (PPERule.sector.is_(None)),
    )).all()
    # Exact role + sector wins, followed by either single-field rule.
    return max(rules, key=lambda r: (int(r.role is not None) + int(r.sector is not None), -r.id), default=None)


def create_inspection(db: Session, device_code: str, nfc_id: str) -> Inspection:
    employee = db.scalar(select(Employee).where(Employee.nfc_id == nfc_id))
    if employee is None:
        raise HTTPException(404, "NFC desconhecido")
    if not employee.active:
        raise HTTPException(409, "Colaborador inativo")
    rule = applicable_rule(db, employee)
    if rule is None:
        raise HTTPException(409, "Nenhuma regra de EPI aplicável ao colaborador")
    device = db.scalar(select(Device).where(Device.device_id == device_code))
    if device is None:
        raise HTTPException(404, "Dispositivo desconhecido; envie heartbeat primeiro")
    inspection = Inspection(employee_id=employee.id, device_id=device.id, required_ppe=list(rule.required_ppe))
    db.add(inspection)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Dispositivo já possui inspeção pendente ou em processamento") from None
    db.refresh(inspection)
    preview.stop(device_code)
    return inspection


def process_inspection(db: Session, inspection: Inspection, image: bytes, provider: VisionProvider) -> Inspection:
    claim = db.execute(update(Inspection).where(
        Inspection.id == inspection.id, Inspection.status == "pending"
    ).values(status="processing"))
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Inspeção não está pendente")
    db.commit()
    db.refresh(inspection)
    started = time.perf_counter()
    try:
        result = provider.analyze(image)
        detected = list(dict.fromkeys(d.label for d in result.detections))
        missing = [label for label in inspection.required_ppe if label not in detected]
        inspection.detections = [Detection(
            label=d.label, confidence=d.confidence,
            x1=d.bbox[0], y1=d.bbox[1], x2=d.bbox[2], y2=d.bbox[3],
        ) for d in result.detections]
        inspection.detected_ppe = detected
        inspection.missing_ppe = missing
        inspection.status = "non_compliant" if missing else "compliant"
        if result.annotated_image:
            inspection.annotated_image_path = save_annotated(inspection.id, result.annotated_image)
    except Exception as exc:
        inspection.status = "error"
        inspection.error = str(exc)[:500]
        inspection.processing_time_ms = round((time.perf_counter() - started) * 1000)
        db.commit()
        publish(f"safebox/{inspection.device.device_id}/inspection/result", {
            "inspection_id": inspection.id, "status": "error", "missing_ppe": [], "annotated_image_url": None,
        })
        raise HTTPException(502, "Erro ao analisar imagem; inspeção salva com status error") from exc
    inspection.processing_time_ms = round((time.perf_counter() - started) * 1000)
    db.commit()
    db.refresh(inspection)
    publish(f"safebox/{inspection.device.device_id}/inspection/result", {
        "inspection_id": inspection.id,
        "status": inspection.status,
        "missing_ppe": inspection.missing_ppe,
        "annotated_image_url": f"/api/inspections/{inspection.id}/image/annotated" if inspection.annotated_image_path else None,
    })
    return inspection
