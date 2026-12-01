import base64
import time

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from ..database import get_db
from ..models import Device, Inspection
from ..security import require_admin
from ..services.dev_images import clear_images, get_image, get_metadata, list_images
from ..services.dev_mqtt import debug_mqtt_monitor
from ..services.image import read_jpeg_request
from ..services.mqtt import publish
from ..vision.base import VisionProvider
from ..vision.factory import get_vision_provider
from .devices import device_view
from .inspections import find_inspection

router = APIRouter(prefix="/api/dev", tags=["development"], dependencies=[Depends(require_admin)])


@router.get("/overview")
def overview(db: Session = Depends(get_db), provider: VisionProvider = Depends(get_vision_provider)):
    try:
        db.execute(text("SELECT 1"))
        database_ok = True
    except SQLAlchemyError:
        database_ok = False
    if database_ok:
        devices = db.scalars(select(Device).order_by(Device.last_seen.desc())).all()
        last_inspection = db.scalar(select(Inspection).order_by(Inspection.id.desc()).limit(1))
    else:
        devices, last_inspection = [], None
    images = list_images()
    mqtt_status = debug_mqtt_monitor.status()
    return {
        "backend_online": True, "database_ok": database_ok,
        "mqtt": mqtt_status, "vision_provider": type(provider).__name__,
        "devices_online": sum(device_view(d)["status"] == "online" for d in devices),
        "last_device": device_view(devices[0]) if devices else None,
        "last_inspection": {"id": last_inspection.id, "status": last_inspection.status,
                            "timestamp": last_inspection.timestamp.isoformat()} if last_inspection else None,
        "last_image": images[0]["received_at"] if images else None,
        "image_count": len(images), "mqtt_message_count": mqtt_status["message_count"],
    }


@router.get("/images")
def images(db: Session = Depends(get_db)):
    result = []
    for item in list_images():
        inspection = db.get(Inspection, item["inspection_id"])
        result.append({**item, "status": inspection.status if inspection else "unknown",
                       "processing_time_ms": inspection.processing_time_ms if inspection else None})
    return result


@router.get("/images/{image_id}/details")
def image_details(image_id: int, db: Session = Depends(get_db)):
    metadata = get_metadata(image_id)
    inspection = find_inspection(db, metadata["inspection_id"])
    return {**metadata,
            "status": inspection.status, "processing_time_ms": inspection.processing_time_ms,
            "required_ppe": inspection.required_ppe, "detected_ppe": inspection.detected_ppe,
            "missing_ppe": inspection.missing_ppe, "error": inspection.error,
            "detections": [{"label": d.label, "confidence": d.confidence,
                            "bbox": [d.x1, d.y1, d.x2, d.y2]} for d in inspection.detections],
            "original_url": f"/api/dev/images/{image_id}",
            "annotated_url": f"/api/dev/images/{image_id}/annotated" if get_annotated_available(image_id) else None}


def get_annotated_available(image_id: int) -> bool:
    try:
        get_image(image_id, annotated=True)
        return True
    except HTTPException:
        return False


@router.get("/images/{image_id}")
def original_image(image_id: int):
    return FileResponse(get_image(image_id), media_type="image/jpeg")


@router.get("/images/{image_id}/annotated")
def annotated_image(image_id: int):
    return FileResponse(get_image(image_id, annotated=True), media_type="image/jpeg")


@router.delete("/images")
def delete_images():
    return {"deleted": clear_images()}


@router.post("/vision/analyze")
async def analyze_image(request: Request, provider: VisionProvider = Depends(get_vision_provider)):
    image = await read_jpeg_request(request)
    started = time.perf_counter()
    try:
        result = await run_in_threadpool(provider.analyze, image)
    except Exception as exc:
        raise HTTPException(502, f"VisionProvider falhou: {str(exc)[:200]}") from exc
    return {
        "detections": [{"label": d.label, "confidence": d.confidence, "bbox": d.bbox}
                       for d in result.detections],
        "processing_time_ms": round((time.perf_counter() - started) * 1000),
        "annotated_image_base64": base64.b64encode(result.annotated_image).decode("ascii")
        if result.annotated_image else None,
    }


@router.get("/mqtt/status")
def mqtt_status():
    return debug_mqtt_monitor.status()


@router.get("/mqtt/messages")
def mqtt_messages():
    return debug_mqtt_monitor.messages()


class PublishInput(BaseModel):
    topic: str = Field(min_length=1, max_length=200)
    payload: str = Field(max_length=4096)


@router.post("/mqtt/publish")
def publish_message(body: PublishInput):
    if any(char in body.topic for char in ("#", "+", "\x00")):
        raise HTTPException(422, "Tópico MQTT inválido para publicação")
    if not publish(body.topic, body.payload):
        raise HTTPException(503, "Broker MQTT indisponível")
    return {"published": True}
