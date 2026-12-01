import json
from io import BytesIO
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageOps

from .base import VisionProvider
from .schemas import VisionDetection, VisionResult

# Model classes -> labels used by the PPE rules. "goggles" is the rules' "glasses".
LABELS = {"person": "person", "helmet": "helmet", "vest": "vest", "mask": "mask", "goggles": "glasses"}
COLORS = {"person": "#2563eb", "helmet": "#eab308", "vest": "#16a34a", "mask": "#9333ea", "glasses": "#ea580c"}


class HttpVisionProvider(VisionProvider):
    """Calls the safebox-ia service (vision/server.py) and draws its boxes."""

    supported_ppe = frozenset(LABELS.values()) - {"person"}

    def __init__(self, url: str, timeout: float = 30):
        self.url = url.rstrip("/")
        self.timeout = timeout

    def analyze(self, image: bytes) -> VisionResult:
        request = Request(f"{self.url}/analyze", data=image, method="POST",
                          headers={"Content-Type": "image/jpeg"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read())
        except HTTPError as exc:
            raise RuntimeError(f"Serviço de IA respondeu HTTP {exc.code}: {exc.read()[:200].decode(errors='replace')}") from exc
        except (URLError, TimeoutError, OSError) as exc:
            raise RuntimeError(f"Serviço de IA indisponível em {self.url}: {exc}") from exc
        detections = []
        for item in payload["detections"]:
            label = LABELS.get(item["class_name"], item["class_name"])
            box = item["bbox"]
            bbox = tuple(round(box[key]) for key in ("x1", "y1", "x2", "y2"))
            detections.append(VisionDetection(label, float(item["confidence"]), bbox))
        return VisionResult(detections=detections, annotated_image=annotate(image, detections))


def annotate(image: bytes, detections: list[VisionDetection]) -> bytes:
    # The model's boxes refer to the EXIF-oriented image, so draw on that orientation.
    with Image.open(BytesIO(image)) as opened:
        picture = ImageOps.exif_transpose(opened).convert("RGB")
    draw = ImageDraw.Draw(picture)
    width = max(2, max(picture.size) // 300)
    for detection in detections:
        color = COLORS.get(detection.label, "#dc2626")
        x1, y1, x2, y2 = detection.bbox
        draw.rectangle((x1, y1, x2, y2), outline=color, width=width)
        draw.text((x1 + 4, max(0, y1 - 14)), f"{detection.label} {detection.confidence:.0%}", fill=color)
    output = BytesIO()
    picture.save(output, format="JPEG", quality=85)
    return output.getvalue()
