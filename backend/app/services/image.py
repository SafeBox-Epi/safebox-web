from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from fastapi import HTTPException

from ..config import settings

IMAGE_DIR = Path("data/annotated")


def validate_jpeg(data: bytes) -> None:
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise HTTPException(422, "Imagem JPEG inválida ou upload incompleto")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "JPEG":
                raise ValueError("Formato inválido")
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(422, "Imagem JPEG inválida") from None


def cleanup_images() -> None:
    if not IMAGE_DIR.exists():
        return
    now = datetime.now(timezone.utc).timestamp()
    for path in IMAGE_DIR.glob("*.jpg"):
        if now - path.stat().st_mtime > settings.image_retention_minutes * 60:
            path.unlink(missing_ok=True)


def save_annotated(inspection_id: int, data: bytes) -> str:
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    path = IMAGE_DIR / f"{inspection_id}.jpg"
    path.write_bytes(data)
    return str(path)
