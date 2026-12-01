"""Short-lived image captures for hardware integration. No debug data enters SQLite."""

import json
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image
from fastapi import HTTPException

from ..config import settings
from ..models import Inspection

DEBUG_DIR = Path("data/debug-images")


def _paths(image_id: int) -> tuple[Path, Path, Path]:
    return (DEBUG_DIR / f"{image_id}.jpg", DEBUG_DIR / f"{image_id}.json",
            DEBUG_DIR / f"{image_id}-annotated.jpg")


def cleanup() -> None:
    if not DEBUG_DIR.exists():
        return
    now = datetime.now(timezone.utc).timestamp()
    records = []
    for record in DEBUG_DIR.glob("*.json"):
        if not record.stem.isdecimal():
            continue
        try:
            records.append((record.stat().st_mtime, int(record.stem)))
        except FileNotFoundError:
            continue
    for index, (received, image_id) in enumerate(sorted(records, reverse=True)):
        if index >= settings.dev_max_images or now - received > settings.dev_image_retention_minutes * 60:
            for path in _paths(image_id):
                path.unlink(missing_ok=True)


def store_original(inspection: Inspection, image: bytes) -> None:
    DEBUG_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(BytesIO(image)) as picture:
        width, height = picture.size
    original, metadata, _ = _paths(inspection.id)
    original.write_bytes(image)
    details = {
        "id": str(inspection.id), "inspection_id": inspection.id,
        "device_id": inspection.device.device_id, "employee": inspection.employee.name,
        "received_at": datetime.now(timezone.utc).isoformat(),
        "width": width, "height": height, "size_bytes": len(image),
        "content_type": "image/jpeg",
    }
    temporary = metadata.with_suffix(".tmp")
    temporary.write_text(json.dumps(details), encoding="utf-8")
    temporary.replace(metadata)
    cleanup()


def store_annotated(inspection_id: int, annotated_path: str | None) -> None:
    if not annotated_path:
        return
    _, metadata, target = _paths(inspection_id)
    if metadata.is_file() and Path(annotated_path).is_file():
        target.write_bytes(Path(annotated_path).read_bytes())


def list_images() -> list[dict]:
    cleanup()
    images = []
    for record in DEBUG_DIR.glob("*.json") if DEBUG_DIR.exists() else []:
        if not record.stem.isdecimal():
            continue
        try:
            images.append(json.loads(record.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return sorted(images, key=lambda item: item["received_at"], reverse=True)


def get_image(image_id: int, annotated: bool = False) -> Path:
    cleanup()
    original, metadata, processed = _paths(image_id)
    path = processed if annotated else original
    if not metadata.is_file() or not path.is_file():
        raise HTTPException(404, "Imagem temporária não disponível ou expirada")
    return path


def get_metadata(image_id: int) -> dict:
    get_image(image_id)
    _, metadata, _ = _paths(image_id)
    return json.loads(metadata.read_text(encoding="utf-8"))


def clear_images() -> int:
    if not DEBUG_DIR.exists():
        return 0
    count = len(list(DEBUG_DIR.glob("*.json")))
    for path in DEBUG_DIR.iterdir():
        if path.is_file() and path.suffix in (".jpg", ".json"):
            path.unlink(missing_ok=True)
    return count
