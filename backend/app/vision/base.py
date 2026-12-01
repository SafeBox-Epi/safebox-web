from abc import ABC, abstractmethod

from .schemas import VisionResult


class VisionProvider(ABC):
    supported_ppe: frozenset[str] | None = None

    @abstractmethod
    def analyze(self, image: bytes) -> VisionResult:
        """Detect objects in JPEG bytes; never decide compliance."""
