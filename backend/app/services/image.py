from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError
from fastapi import HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from ..config import settings

IMAGE_DIR = Path("data/annotated")
# libjpeg zeroes every block after the scan data ends early and decodes them as flat
# mid-gray; Pillow does not surface that warning, so the filled band is detected instead.
MISSING_SCAN_FILL = ((128, 128),) * 3
MISSING_SCAN_ROWS = 8


def validate_jpeg(data: bytes) -> None:
    if not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise HTTPException(422, "Imagem JPEG inválida ou upload incompleto")
    try:
        with Image.open(BytesIO(data)) as image:
            if image.format != "JPEG":
                raise ValueError("Formato inválido")
            image.verify()
        with Image.open(BytesIO(data)) as image:
            picture = image.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError):
        raise HTTPException(422, "Imagem JPEG inválida") from None
    width, height = picture.size
    bottom = picture.crop((0, max(0, height - MISSING_SCAN_ROWS), width, height))
    if bottom.getextrema() == MISSING_SCAN_FILL:
        raise HTTPException(422, "Imagem JPEG incompleta: dados da varredura terminaram antes do fim")


async def read_jpeg_request(request: Request) -> bytes:
    if request.headers.get("content-type", "").split(";")[0] != "image/jpeg":
        raise HTTPException(415, "Envie bytes JPEG com Content-Type: image/jpeg")
    image = bytearray()
    try:
        async for chunk in request.stream():
            image.extend(chunk)
            if len(image) > settings.max_image_bytes:
                raise HTTPException(413, "Imagem excede o limite configurado")
    except (ClientDisconnect, RuntimeError):
        raise HTTPException(400, "Upload interrompido") from None
    data = bytes(image)
    await run_in_threadpool(validate_jpeg, data)
    return data


def cleanup_images() -> None:
    if not IMAGE_DIR.exists():
        return
    now = datetime.now(timezone.utc).timestamp()
    for path in IMAGE_DIR.glob("*.jpg"):
        try:
            age = now - path.stat().st_mtime
        except FileNotFoundError:
            continue
        if age > settings.image_retention_minutes * 60:
            path.unlink(missing_ok=True)


def save_annotated(inspection_id: int, data: bytes) -> str:
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    path = IMAGE_DIR / f"{inspection_id}.jpg"
    path.write_bytes(data)
    return str(path)
