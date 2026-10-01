from io import BytesIO
from dataclasses import replace

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.vision.factory import get_vision_provider
from app.vision.mock import MockVisionProvider
from app.vision.schemas import VisionDetection, VisionResult


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def test_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[get_vision_provider] = lambda: MockVisionProvider(["helmet", "vest", "glasses"])
    monkeypatch.setattr("app.services.dev_images.DEBUG_DIR", tmp_path / "debug-images")
    monkeypatch.setattr("app.services.dev_mqtt.debug_mqtt_monitor.start", lambda: None)
    monkeypatch.setattr("app.services.dev_mqtt.debug_mqtt_monitor.stop", lambda: None)
    monkeypatch.setattr("app.services.inspection.publish", lambda *_: True)
    monkeypatch.setattr("app.routes.devices.publish", lambda *_: True)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


@pytest.fixture
def auth(client):
    response = client.post("/api/auth/login", json={"username": "admin", "password": "admin"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def device():
    return {"X-Device-Key": "change-device-key"}


def jpeg():
    output = BytesIO()
    Image.new("RGB", (320, 240), "white").save(output, "JPEG")
    return output.getvalue()


def setup_worker(client, auth, device):
    assert client.post("/api/devices/safebox-01/heartbeat", headers=device, json={}).status_code == 200
    employee = client.post("/api/employees", headers=auth, json={
        "name": "Lucas", "nfc_id": "ABC123", "role": "Eletricista", "sector": "Manutenção", "active": True,
    })
    assert employee.status_code == 201
    return employee.json()["id"]


def add_rule(client, auth, required):
    response = client.post("/api/ppe-rules", headers=auth, json={
        "name": "Eletricista / Manutenção", "role": "Eletricista", "sector": "Manutenção",
        "required_ppe": required,
    })
    assert response.status_code == 201
    return response.json()["id"]


def test_employee_creation_and_nfc_lookup(client, auth, device):
    employee_id = setup_worker(client, auth, device)
    response = client.get("/api/employees/nfc/ABC123", headers=device)
    assert response.status_code == 200
    assert response.json()["id"] == employee_id
    assert client.get("/api/employees/nfc/UNKNOWN", headers=device).status_code == 404
    assert client.get("/api/employees").status_code == 401


def test_rule_selection_and_crud(client, auth, device):
    setup_worker(client, auth, device)
    general = client.post("/api/ppe-rules", headers=auth, json={
        "name": "Manutenção", "role": None, "sector": "Manutenção", "required_ppe": ["boots"],
    })
    assert general.status_code == 201
    specific = add_rule(client, auth, ["helmet", "vest", "glasses"])
    response = client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "ABC123"})
    assert response.status_code == 201
    assert response.json()["required_ppe"] == ["helmet", "vest", "glasses"]
    assert client.get(f"/api/ppe-rules/{specific}", headers=auth).status_code == 200
    assert client.put(f"/api/ppe-rules/{specific}", headers=auth, json={
        "name": "Atualizada", "role": "Eletricista", "sector": "Manutenção", "required_ppe": ["helmet"],
    }).status_code == 200
    assert client.delete(f"/api/ppe-rules/{specific}", headers=auth).status_code == 204


def test_compliant_processing_and_duplicate_prevention(client, auth, device):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet", "vest", "glasses"])
    created = client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "ABC123"})
    assert created.status_code == 201
    inspection_id = created.json()["inspection_id"]
    assert client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "ABC123"}).status_code == 409
    result = client.post(f"/api/inspections/{inspection_id}/image", headers={**device, "Content-Type": "image/jpeg"}, content=jpeg())
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "compliant"
    assert result.json()["missing_ppe"] == []
    assert len(result.json()["detections"]) == 3
    assert client.get(result.json()["annotated_image_url"], headers=device).headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/inspections/{inspection_id}", headers=auth).json()["status"] == "compliant"
    assert client.get("/api/dashboard/summary", headers=auth).json()["compliance_rate"] == 100


def test_non_compliant_processing(client, auth, device):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet", "vest", "glasses"])
    app.dependency_overrides[get_vision_provider] = lambda: MockVisionProvider(["helmet", "vest"])
    created = client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "ABC123"})
    inspection_id = created.json()["inspection_id"]
    result = client.post(f"/api/inspections/{inspection_id}/image", headers={**device, "Content-Type": "image/jpeg"}, content=jpeg())
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "non_compliant"
    assert result.json()["missing_ppe"] == ["glasses"]
    assert client.get("/api/inspections?status=non_compliant", headers=auth).json()[0]["id"] == inspection_id


def test_invalid_nfc_image_and_device_key(client, auth, device):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])
    assert client.post("/api/inspections", json={"device_id": "safebox-01", "nfc_id": "ABC123"}).status_code == 401
    assert client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "UNKNOWN"}).status_code == 404
    created = client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "ABC123"})
    inspection_id = created.json()["inspection_id"]
    invalid = client.post(f"/api/inspections/{inspection_id}/image", headers={**device, "Content-Type": "image/jpeg"}, content=b"bad")
    assert invalid.status_code == 422
    assert client.get(f"/api/inspections/{inspection_id}", headers=auth).json()["status"] == "pending"


def test_inactive_employee_and_missing_rule(client, auth, device):
    employee_id = setup_worker(client, auth, device)
    payload = {"device_id": "safebox-01", "nfc_id": "ABC123"}
    assert client.post("/api/inspections", headers=device, json=payload).status_code == 409
    add_rule(client, auth, ["helmet"])
    assert client.delete(f"/api/employees/{employee_id}", headers=auth).status_code == 204
    response = client.post("/api/inspections", headers=device, json=payload)
    assert response.status_code == 409
    assert response.json()["detail"] == "Colaborador inativo"


def test_provider_failure_is_persisted(client, auth, device):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])

    class BrokenProvider:
        def analyze(self, image):
            raise RuntimeError("model unavailable")

    app.dependency_overrides[get_vision_provider] = lambda: BrokenProvider()
    inspection_id = client.post("/api/inspections", headers=device, json={
        "device_id": "safebox-01", "nfc_id": "ABC123",
    }).json()["inspection_id"]
    response = client.post(f"/api/inspections/{inspection_id}/image", headers={**device, "Content-Type": "image/jpeg"}, content=jpeg())
    assert response.status_code == 502
    stored = client.get(f"/api/inspections/{inspection_id}", headers=auth).json()
    assert stored["status"] == "error"
    assert "model unavailable" in stored["error"]


def test_result_without_annotation_and_mqtt_outage(client, auth, device, monkeypatch):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])

    class PlainProvider:
        def analyze(self, image):
            return VisionResult(detections=[VisionDetection("helmet", 0.9, (1, 2, 10, 20))])

    app.dependency_overrides[get_vision_provider] = lambda: PlainProvider()
    monkeypatch.setattr("app.services.inspection.publish", lambda *_: False)
    inspection_id = client.post("/api/inspections", headers=device, json={
        "device_id": "safebox-01", "nfc_id": "ABC123",
    }).json()["inspection_id"]
    result = client.post(f"/api/inspections/{inspection_id}/image", headers={**device, "Content-Type": "image/jpeg"}, content=jpeg())
    assert result.status_code == 200
    assert result.json()["status"] == "compliant"
    assert result.json()["annotated_image_url"] is None
    assert client.get(f"/api/inspections/{inspection_id}/image/annotated", headers=device).status_code == 404
    assert client.get(f"/api/inspections/{inspection_id}", headers=auth).json()["status"] == "compliant"


def test_dev_images_and_overview(client, auth, device):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])
    created = client.post("/api/inspections", headers=auth, json={
        "device_id": "safebox-01", "nfc_id": "ABC123",
    })
    assert created.status_code == 201
    image_id = created.json()["inspection_id"]
    uploaded = client.post(f"/api/inspections/{image_id}/image",
                           headers={**auth, "Content-Type": "image/jpeg"}, content=jpeg())
    assert uploaded.status_code == 200
    assert client.get("/api/dev/images").status_code == 401
    listing = client.get("/api/dev/images", headers=auth)
    assert listing.status_code == 200
    assert listing.json()[0]["inspection_id"] == image_id
    details = client.get(f"/api/dev/images/{image_id}/details", headers=auth).json()
    assert (details["width"], details["height"]) == (320, 240)
    assert details["size_bytes"] == len(jpeg())
    assert details["detections"][0]["label"] == "helmet"
    assert details["status"] == "compliant"
    assert client.get(f"/api/dev/images/{image_id}", headers=auth).content.startswith(b"\xff\xd8")
    assert client.get(f"/api/dev/images/{image_id}/annotated", headers=auth).status_code == 200
    overview = client.get("/api/dev/overview", headers=auth).json()
    assert overview["database_ok"] is True
    assert overview["image_count"] == 1
    assert overview["vision_provider"] == "MockVisionProvider"
    assert client.delete("/api/dev/images", headers=auth).json()["deleted"] == 1
    assert client.get(f"/api/dev/images/{image_id}", headers=auth).status_code == 404


def test_manual_vision_and_mqtt_publish(client, auth, monkeypatch):
    analyzed = client.post("/api/dev/vision/analyze", headers={**auth, "Content-Type": "image/jpeg"}, content=jpeg())
    assert analyzed.status_code == 200
    assert analyzed.json()["detections"][0]["label"] == "helmet"
    assert analyzed.json()["annotated_image_base64"]
    invalid = client.post("/api/dev/vision/analyze", headers={**auth, "Content-Type": "image/jpeg"}, content=b"broken")
    assert invalid.status_code == 422
    sent = []
    monkeypatch.setattr("app.routes.dev.publish", lambda topic, payload: sent.append((topic, payload)) or True)
    response = client.post("/api/dev/mqtt/publish", headers=auth, json={
        "topic": "safebox/safebox-01/test", "payload": '{"message":"teste"}',
    })
    assert response.status_code == 200
    assert sent == [("safebox/safebox-01/test", '{"message":"teste"}')]
    assert client.post("/api/dev/mqtt/publish", headers=auth,
                       json={"topic": "safebox/#", "payload": "bad"}).status_code == 422


def test_debug_image_limit_keeps_newest_capture(client, auth, device, monkeypatch):
    from app.config import settings
    import app.services.dev_images as dev_images

    monkeypatch.setattr(dev_images, "settings", replace(settings, dev_max_images=1))
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])
    ids = []
    for _ in range(2):
        created = client.post("/api/inspections", headers=device, json={
            "device_id": "safebox-01", "nfc_id": "ABC123",
        })
        image_id = created.json()["inspection_id"]
        ids.append(image_id)
        assert client.post(f"/api/inspections/{image_id}/image",
                           headers={**device, "Content-Type": "image/jpeg"}, content=jpeg()).status_code == 200
    assert [item["inspection_id"] for item in client.get("/api/dev/images", headers=auth).json()] == [ids[1]]
    assert client.get(f"/api/dev/images/{ids[0]}", headers=auth).status_code == 404
    assert client.get(f"/api/inspections/{ids[0]}", headers=auth).status_code == 200
