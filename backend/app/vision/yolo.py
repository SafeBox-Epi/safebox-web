import json
from io import BytesIO
from math import ceil, floor
from urllib.error import URLError
from urllib.request import Request, urlopen

from PIL import Image, ImageDraw, ImageOps

from .base import VisionProvider
from .schemas import VisionDetection, VisionResult

CLASS_LABELS = {
    "person": "person", "helmet": "helmet", "vest": "vest", "mask": "mask", "goggles": "glasses",
}


class YoloVisionProvider(VisionProvider):
    supported_ppe = frozenset(CLASS_LABELS.values()) - {"person"}

    def __init__(self, url: str, timeout: float):
        self.url = f"{url.rstrip('/')}/analyze"
        self.timeout = timeout

    def analyze(self, image: bytes) -> VisionResult:
        request = Request(self.url, data=image, headers={"Content-Type": "image/jpeg"})
        try:
            with urlopen(request, timeout=self.timeout) as response:
                result = json.load(response)
        except (URLError, TimeoutError) as exc:
            raise RuntimeError(f"Serviço de visão indisponível: {exc}") from exc

        with Image.open(BytesIO(image)) as source:
            picture = ImageOps.exif_transpose(source).convert("RGB")
        width, height = picture.size
        objects = result["detections"]
        if result["image"] != {"width": width, "height": height} or not isinstance(objects, list):
            raise ValueError("Resposta do serviço de visão inválida")

        draw = ImageDraw.Draw(picture)
        detections = []
        for item in objects:
            label = CLASS_LABELS[item["class_name"]]
            confidence = float(item["confidence"])
            x1, y1, x2, y2 = (float(item["bbox"][key]) for key in ("x1", "y1", "x2", "y2"))
            if not (0 <= confidence <= 1 and 0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height):
                raise ValueError("Detecção do serviço de visão inválida")
            bbox = (floor(x1), floor(y1), ceil(x2), ceil(y2))
            detections.append(VisionDetection(label, confidence, bbox))
            draw.rectangle(bbox, outline="#16a34a", width=max(1, width // 160))
            draw.text(bbox[:2], f"{item['label']} {confidence:.0%}", fill="#16a34a")

        output = BytesIO()
        picture.save(output, format="JPEG", quality=85)
        return VisionResult(detections=detections, annotated_image=output.getvalue())
