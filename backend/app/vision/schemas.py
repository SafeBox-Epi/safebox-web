from dataclasses import dataclass, field


@dataclass(frozen=True)
class VisionDetection:
    label: str
    confidence: float
    bbox: tuple[int, int, int, int]


@dataclass(frozen=True)
class VisionResult:
    detections: list[VisionDetection] = field(default_factory=list)
    annotated_image: bytes | None = None
