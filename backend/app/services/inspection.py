import logging
import time
from datetime import timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import Detection, Device, Employee, Inspection, PPERule, utcnow
from ..schemas import PPE_ITEMS
from ..vision.base import VisionProvider
from .dev_images import store_annotated, store_original
from .image import cleanup_images, save_annotated
from .mqtt import publish
from . import preview

logger = logging.getLogger(__name__)
PENDING_TIMEOUT = timedelta(seconds=120)
PENDING_EXPIRED = "Tempo para enviar a foto esgotado. Inicie outra inspeção."


def applicable_rule(db: Session, employee: Employee) -> PPERule | None:
    rules = db.scalars(select(PPERule).where(
        (PPERule.role == employee.role) | (PPERule.role.is_(None)),
        (PPERule.sector == employee.sector) | (PPERule.sector.is_(None)),
    )).all()
    # Exact role + sector wins, followed by either single-field rule.
    return max(rules, key=lambda r: (int(r.role is not None) + int(r.sector is not None), -r.id), default=None)


def supported_ppe(provider: VisionProvider) -> frozenset[str]:
    labels = getattr(provider, "supported_ppe", None)
    return frozenset(PPE_ITEMS) if labels is None else labels


def require_supported_ppe(required: list[str], provider: VisionProvider) -> None:
    unsupported = [label for label in required if label not in supported_ppe(provider)]
    if unsupported:
        raise HTTPException(409, f"O modelo não verifica os EPIs exigidos pela regra: {', '.join(unsupported)}")


def expire_pending(db: Session, inspection: Inspection) -> None:
    if inspection.status != "pending":
        return
    timestamp = inspection.timestamp
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    if utcnow() - timestamp < PENDING_TIMEOUT:
        return
    db.execute(update(Inspection).where(Inspection.id == inspection.id, Inspection.status == "pending")
               .values(status="error", error=PENDING_EXPIRED))
    db.commit()
    db.refresh(inspection)


def active_inspection(db: Session, device_id: int) -> Inspection | None:
    inspection = db.scalar(select(Inspection).where(
        Inspection.device_id == device_id, Inspection.status.in_(("pending", "processing")),
    ))
    if inspection:
        expire_pending(db, inspection)
        if inspection.status in ("pending", "processing"):
            return inspection
    return None


def create_inspection(db: Session, device_code: str, nfc_id: str, provider: VisionProvider) -> Inspection:
    employee = db.scalar(select(Employee).where(Employee.nfc_id == nfc_id))
    if employee is None:
        raise HTTPException(404, "NFC desconhecido")
    if not employee.active:
        raise HTTPException(409, "Colaborador inativo")
    rule = applicable_rule(db, employee)
    if rule is None:
        raise HTTPException(409, "Nenhuma regra de EPI aplicável ao colaborador")
    require_supported_ppe(rule.required_ppe, provider)
    device = db.scalar(select(Device).where(Device.device_id == device_code))
    if device is None:
        raise HTTPException(404, "Dispositivo desconhecido; envie heartbeat primeiro")
    if active_inspection(db, device.id):
        raise HTTPException(409, "Dispositivo já possui inspeção pendente ou em processamento")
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
    expire_pending(db, inspection)
    if inspection.error == PENDING_EXPIRED:
        raise HTTPException(409, PENDING_EXPIRED)
    claim = db.execute(update(Inspection).where(
        Inspection.id == inspection.id, Inspection.status == "pending"
    ).values(status="processing"))
    if claim.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Inspeção não está pendente")
    db.commit()
    db.refresh(inspection)
    try:
        cleanup_images()
        store_original(inspection, image)
    except (OSError, ValueError) as exc:
        logger.warning("Não foi possível registrar imagem de debug: %s", exc)
    started = time.perf_counter()
    try:
        require_supported_ppe(inspection.required_ppe, provider)
        result = provider.analyze(image)
        detections = [Detection(
            label=d.label, confidence=d.confidence,
            x1=d.bbox[0], y1=d.bbox[1], x2=d.bbox[2], y2=d.bbox[3],
        ) for d in result.detections]
        detected = list(dict.fromkeys(d.label for d in detections if d.label in PPE_ITEMS))
    except Exception as exc:
        inspection.status = "error"
        inspection.error = str(exc.detail if isinstance(exc, HTTPException) else exc)[:500]
        inspection.processing_time_ms = round((time.perf_counter() - started) * 1000)
        db.commit()
        publish(f"safebox/{inspection.device.device_id}/inspection/result", {
            "inspection_id": inspection.id, "status": "error", "missing_ppe": [], "annotated_image_url": None,
        })
        if isinstance(exc, HTTPException):
            raise
        raise HTTPException(502, "Erro ao analisar imagem; inspeção salva com status error") from exc
    inspection.detections = detections
    inspection.detected_ppe = detected
    inspection.missing_ppe = [label for label in inspection.required_ppe if label not in detected]
    inspection.status = "non_compliant" if inspection.missing_ppe else "compliant"
    if result.annotated_image:
        try:
            inspection.annotated_image_path = save_annotated(inspection.id, result.annotated_image)
            store_annotated(inspection.id, inspection.annotated_image_path)
        except OSError as exc:
            logger.warning("Não foi possível registrar imagem anotada: %s", exc)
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
