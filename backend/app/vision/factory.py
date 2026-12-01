from functools import lru_cache

from ..config import settings
from .base import VisionProvider
from .http import HttpVisionProvider
from .mock import MockVisionProvider
from .yolo import YoloVisionProvider


@lru_cache
def get_vision_provider() -> VisionProvider:
    if settings.vision_provider == "mock":
        return MockVisionProvider()
    if settings.vision_provider == "http":
        return HttpVisionProvider(settings.vision_url, settings.vision_timeout_seconds)
    if settings.vision_provider == "yolo":
        return YoloVisionProvider(settings.vision_url, settings.vision_timeout_seconds)
    raise ValueError(f"VISION_PROVIDER não suportado: {settings.vision_provider}")
