from functools import lru_cache

from ..config import settings
from .base import VisionProvider
from .mock import MockVisionProvider


@lru_cache
def get_vision_provider() -> VisionProvider:
    if settings.vision_provider == "mock":
        return MockVisionProvider()
    raise ValueError(f"VISION_PROVIDER não suportado: {settings.vision_provider}")
