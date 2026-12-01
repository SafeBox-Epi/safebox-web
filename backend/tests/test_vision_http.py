import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO

import pytest
from PIL import Image

from app.main import app
from app.vision import factory
from app.vision.factory import get_vision_provider
from app.vision.http import HttpVisionProvider
from test_api import add_rule, auth, client, device, jpeg, setup_worker  # noqa: F401


def ia_detection(class_name, class_id, x1=10.4, y1=20.6, x2=100.2, y2=200.7, confidence=0.9):
    return {"class_id": class_id, "class_name": class_name, "label": class_name, "confidence": confidence,
            "bbox": {"x1": x1, "y1": y1, "x2": x2, "y2": y2}}


class FakeIA:
    """Real HTTP server answering like safebox-ia's vision/server.py."""

    def __init__(self):
        self.status = 200
        self.detections = []
        self.received = []
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                fake.received.append((self.path, self.headers["Content-Type"], body))
                payload = {"model_version": "v3", "image": {"width": 320, "height": 240},
                           "detections": fake.detections} if fake.status == 200 else {"detail": "falhou"}
                data = json.dumps(payload).encode()
                self.send_response(fake.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def ia(client, monkeypatch):  # noqa: F811
    fake = FakeIA()
    # Exercise the real factory: VISION_PROVIDER=http pointing at the fake service.
    monkeypatch.setattr(factory, "settings", replace(factory.settings, vision_provider="http", vision_url=fake.url))
    get_vision_provider.cache_clear()
    app.dependency_overrides.pop(get_vision_provider)
    yield fake
    get_vision_provider.cache_clear()
    fake.server.shutdown()
    fake.server.server_close()


def start(client, auth, device):  # noqa: F811
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet", "vest", "glasses"])
    created = client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "ABC123"})
    assert created.status_code == 201
    return created.json()["inspection_id"]


def upload(client, device, inspection_id):  # noqa: F811
    return client.post(f"/api/inspections/{inspection_id}/image",
                       headers={**device, "Content-Type": "image/jpeg"}, content=jpeg())


def test_factory_selects_http_provider(ia):
    provider = get_vision_provider()
    assert isinstance(provider, HttpVisionProvider)
    assert provider.url == ia.url


def test_compliant_inspection_with_ia_service(client, auth, device, ia):  # noqa: F811
    ia.detections = [ia_detection("person", 0), ia_detection("helmet", 1),
                     ia_detection("vest", 2), ia_detection("goggles", 4, confidence=0.55)]
    inspection_id = start(client, auth, device)
    result = upload(client, device, inspection_id)
    assert result.status_code == 200, result.text
    body = result.json()
    assert body["status"] == "compliant"
    assert body["missing_ppe"] == []
    assert body["detected_ppe"] == ["helmet", "vest", "glasses"]
    assert body["detections"][0]["label"] == "person"
    assert body["detections"][3] == {"label": "glasses", "confidence": 0.55, "bbox": [10, 21, 100, 201]}
    path, content_type, sent = ia.received[0]
    assert (path, content_type, sent) == ("/analyze", "image/jpeg", jpeg())
    annotated = client.get(body["annotated_image_url"], headers=device)
    assert annotated.headers["content-type"] == "image/jpeg"
    assert Image.open(BytesIO(annotated.content)).size == (320, 240)


def test_non_compliant_inspection_with_ia_service(client, auth, device, ia):  # noqa: F811
    ia.detections = [ia_detection("person", 0), ia_detection("helmet", 1)]
    result = upload(client, device, start(client, auth, device))
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "non_compliant"
    assert result.json()["missing_ppe"] == ["vest", "glasses"]


def test_no_detections_is_non_compliant(client, auth, device, ia):  # noqa: F811
    result = upload(client, device, start(client, auth, device))
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "non_compliant"
    assert result.json()["detections"] == []


def test_ia_service_error_marks_inspection_error(client, auth, device, ia):  # noqa: F811
    ia.status = 500
    inspection_id = start(client, auth, device)
    assert upload(client, device, inspection_id).status_code == 502
    saved = client.get(f"/api/inspections/{inspection_id}", headers=auth).json()
    assert saved["status"] == "error"
    assert "HTTP 500" in saved["error"]


def test_ia_service_down_marks_inspection_error(client, auth, device, ia):  # noqa: F811
    ia.server.shutdown()
    ia.server.server_close()
    inspection_id = start(client, auth, device)
    assert upload(client, device, inspection_id).status_code == 502
    saved = client.get(f"/api/inspections/{inspection_id}", headers=auth).json()
    assert saved["status"] == "error"
    assert "indisponível" in saved["error"]
    # The device is free for a new attempt after the failure.
    assert client.post("/api/inspections", headers=device,
                       json={"device_id": "safebox-01", "nfc_id": "ABC123"}).status_code == 201
