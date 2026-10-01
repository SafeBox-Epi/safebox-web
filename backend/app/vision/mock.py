from io import BytesIO

from PIL import Image, ImageDraw

from ..config import settings
from .base import VisionProvider
from .schemas import VisionDetection, VisionResult


class MockVisionProvider(VisionProvider):
    """Deterministic detector configured by MOCK_DETECTED_PPE."""

    def __init__(self, labels: list[str] | None = None):
        self.labels = labels if labels is not None else [
            item.strip() for item in settings.mock_detected_ppe.split(",") if item.strip()
        ]

    def analyze(self, image: bytes) -> VisionResult:
        picture = Image.open(BytesIO(image)).convert("RGB")
        width, height = picture.size
        detections = []
        draw = ImageDraw.Draw(picture)
        for index, label in enumerate(self.labels):
            x1 = min(width - 1, int(width * (0.08 + index * 0.08)))
            y1 = min(height - 1, int(height * (0.08 + index * 0.08)))
            x2 = min(width, max(x1 + 1, int(width * (0.55 + index * 0.06))))
            y2 = min(height, max(y1 + 1, int(height * (0.55 + index * 0.06))))
            detection = VisionDetection(label, 0.95, (x1, y1, x2, y2))
            detections.append(detection)
            draw.rectangle(detection.bbox, outline="#16a34a", width=max(1, width // 160))
            draw.text((x1, y1), label, fill="#16a34a")
        output = BytesIO()
        picture.save(output, format="JPEG", quality=85)
        return VisionResult(detections=detections, annotated_image=output.getvalue())
