from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from io import BytesIO
from threading import Event

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import utcnow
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
    monkeypatch.setattr("app.main.engine", engine)
    monkeypatch.setattr("app.main.SessionLocal", session_factory)
    monkeypatch.setattr("app.services.dev_images.DEBUG_DIR", tmp_path / "debug-images")
    monkeypatch.setattr("app.services.image.IMAGE_DIR", tmp_path / "annotated")
    monkeypatch.setattr("app.services.dev_mqtt.debug_mqtt_monitor.start", lambda: None)
    monkeypatch.setattr("app.services.dev_mqtt.debug_mqtt_monitor.stop", lambda: None)
    monkeypatch.setattr("app.services.mqtt.mqtt_publisher.start", lambda: None)
    monkeypatch.setattr("app.services.mqtt.mqtt_publisher.stop", lambda: None)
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


def test_unsupported_ppe_explicitly_blocks_real_inspection(client, auth, device):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet", "boots"])
    body = {"device_id": "safebox-01", "nfc_id": "ABC123"}
    created = client.post("/api/inspections", headers=device, json=body).json()["inspection_id"]

    class RestrictedProvider(MockVisionProvider):
        supported_ppe = frozenset({"helmet", "vest", "glasses", "mask"})

    app.dependency_overrides[get_vision_provider] = lambda: RestrictedProvider()
    caps = client.get("/api/ppe-rules/capabilities", headers=auth).json()
    assert caps["supported_ppe"] == ["helmet", "vest", "glasses", "mask"]
    client.post("/api/devices/safebox-01/heartbeat", headers=device, json={"preview_supported": True})
    for url, headers in [("/api/inspections", device), ("/api/station/sessions", auth)]:
        refused = client.post(url, headers=headers, json=body)
        assert refused.status_code == 409
        assert "boots" in refused.json()["detail"]
    upload = client.post(f"/api/inspections/{created}/image", headers={**device, "Content-Type": "image/jpeg"},
                         content=jpeg())
    assert upload.status_code == 409
    stored = client.get(f"/api/inspections/{created}", headers=auth).json()
    assert stored["status"] == "error"
    assert "boots" in stored["error"]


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


def test_device_active_inspection_recovery(client, auth, device):
    path = "/api/devices/safebox-01/active-inspection"
    assert client.get(path).status_code == 401
    assert client.get(path, headers=device).status_code == 404
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])
    assert client.get(path, headers=device).json() is None
    created = client.post("/api/inspections", headers=device,
                          json={"device_id": "safebox-01", "nfc_id": "ABC123"}).json()
    inspection_id = created["inspection_id"]
    recovered = client.get(path, headers=device)
    assert recovered.status_code == 200
    assert recovered.json()["id"] == inspection_id
    assert recovered.json()["employee"]["nfc_id"] == "ABC123"
    assert recovered.json()["status"] == "pending"
    assert client.get(path, headers=auth).json()["id"] == inspection_id
    client.post("/api/devices/other-device/heartbeat", headers=device, json={})
    assert client.get("/api/devices/other-device/active-inspection", headers=device).json() is None
    response = client.post(f"/api/inspections/{inspection_id}/image",
                           headers={**device, "Content-Type": "image/jpeg"}, content=jpeg())
    assert response.status_code == 200
    assert client.get(path, headers=device).json() is None


@pytest.mark.parametrize("action", ["active", "new", "upload", "station"])
def test_abandoned_pending_inspection_expires(client, auth, device, monkeypatch, action):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])
    body = {"device_id": "safebox-01", "nfc_id": "ABC123"}
    base = "/api/devices/safebox-01"
    client.post(base + "/heartbeat", headers=device, json={"preview_supported": True})
    created = client.post("/api/inspections", headers=device, json=body).json()["inspection_id"]
    assert client.get(base + "/active-inspection", headers=device).json()["id"] == created

    cutoff = utcnow() + timedelta(seconds=121)
    monkeypatch.setattr("app.services.inspection.utcnow", lambda: cutoff)
    path = f"/api/inspections/{created}"
    if action == "active":
        assert client.get(base + "/active-inspection", headers=device).json() is None
    elif action == "new":
        assert client.post("/api/inspections", headers=device, json=body).status_code == 201
    elif action == "upload":
        response = client.post(path + "/image", headers={**device, "Content-Type": "image/jpeg"}, content=jpeg())
        assert response.status_code == 409
        assert "esgotado" in response.json()["detail"]
    else:
        started = client.post("/api/station/sessions", headers=auth, json=body)
        assert started.status_code == 200
        client.delete(f"/api/station/sessions/{started.json()['session_id']}", headers=auth)

    stored = client.get("/api/inspections", headers=auth).json()
    expired = next(item for item in stored if item["id"] == created)
    assert expired["status"] == "error"
    assert "esgotado" in expired["error"]


def test_preview_auth_frames_and_session_isolation(client, auth, device):
    from app.services import preview
    preview._sessions.clear()
    setup_worker(client, auth, device)
    base = '/api/devices/safebox-01'
    assert client.post(base + '/preview').status_code == 401
    assert client.post(base + '/preview', headers=device).status_code == 401
    assert client.post(base + '/preview', headers=auth).status_code == 409
    client.post(base + '/heartbeat', headers=device, json={'preview_supported': True})
    assert client.get(base, headers=auth).json()['preview_supported'] is True
    started = client.post(base + '/preview', headers=auth)
    assert started.status_code == 200
    sid = started.json()['session_id']
    path = base + '/preview/' + sid
    assert client.post(base + '/preview', headers=auth).status_code == 409
    assert client.get(base + '/preview-command', headers=device).json()['session_id'] == sid
    assert client.get(path + '/frame', headers=device).status_code == 401
    assert client.get(path + '/frame', headers=auth).status_code == 204
    assert client.post(path + '/frame', content=jpeg(), headers={'Content-Type': 'image/jpeg'}).status_code == 401
    uploaded = client.post(path + '/frame', content=jpeg(), headers={**device, 'Content-Type': 'image/jpeg'})
    assert uploaded.status_code == 200
    received = client.get(path + '/frame', headers=auth)
    assert received.content == jpeg()
    assert received.headers['cache-control'] == 'no-store'
    assert client.get('/api/inspections', headers=auth).json() == []
    client.delete(base + '/preview/wrong-session', headers=auth)
    assert client.get(path + '/frame', headers=auth).status_code == 200
    client.delete(path, headers=auth)
    assert client.get(path + '/frame', headers=auth).status_code == 410
    assert client.post(path + '/frame', content=jpeg(), headers={**device, 'Content-Type': 'image/jpeg'}).status_code == 410
    assert client.get(base + '/preview-command', headers=device).json() is None


def test_preview_expiry_staleness_and_inspection_interrupt(client, auth, device, monkeypatch):
    from app.services import preview
    preview._sessions.clear()
    clock = [100.0]
    monkeypatch.setattr(preview, 'monotonic', lambda: clock[0])
    setup_worker(client, auth, device)
    add_rule(client, auth, ['helmet'])
    base = '/api/devices/safebox-01'
    client.post(base + '/heartbeat', headers=device, json={'preview_supported': True})
    sid = client.post(base + '/preview', headers=auth).json()['session_id']
    path = base + '/preview/' + sid
    client.post(path + '/frame', content=jpeg(), headers={**device, 'Content-Type': 'image/jpeg'})
    clock[0] += 4
    assert client.get(path + '/frame', headers=auth).status_code == 204
    clock[0] += 27
    assert client.get(path + '/frame', headers=auth).status_code == 410
    assert client.get(base + '/preview-command', headers=device).json() is None
    new = client.post(base + '/preview', headers=auth).json()['session_id']
    client.post('/api/inspections', headers=device, json={'device_id': 'safebox-01', 'nfc_id': 'ABC123'})
    assert client.get(base + '/preview/' + new + '/frame', headers=auth).status_code == 410
    assert client.post(base + '/preview', headers=auth).status_code == 409
    preview._sessions.clear()


def test_station_real_capture_contract(client, auth, device):
    from app.routes import station
    from app.services import preview
    station._sessions.clear(); preview._sessions.clear()
    setup_worker(client, auth, device); add_rule(client, auth, ['helmet'])
    client.post('/api/devices/safebox-01/heartbeat', headers=device, json={'preview_supported': True})
    body = {'device_id': 'safebox-01', 'nfc_id': 'ABC123'}
    assert client.post('/api/station/sessions', json=body).status_code == 401
    assert client.post('/api/station/sessions', headers=auth, json={**body, 'nfc_id': 'UNKNOWN'}).status_code == 404
    started = client.post('/api/station/sessions', headers=auth, json=body)
    assert started.status_code == 200
    s = started.json(); path = '/api/station/sessions/' + s['session_id']
    assert client.get('/api/inspections', headers=auth).json() == []
    assert client.post('/api/station/sessions', headers=auth, json=body).status_code == 409
    assert client.post(path+'/capture', headers=auth).status_code == 409
    image_path = f"/api/devices/safebox-01/preview/{s['preview_session_id']}/frame"
    assert client.post(image_path, headers={**device, 'Content-Type':'image/jpeg'}, content=jpeg()).status_code == 200
    assert client.post(path+'/capture', headers=auth).json()['state'] == 'requested'
    assert client.post(path+'/capture', headers=auth).json()['state'] == 'requested'
    claim = '/api/station/devices/safebox-01/claim'
    assert client.post(claim).status_code == 401
    assert client.post(claim, headers=device).json()['nfc_id'] == 'ABC123'
    assert client.post(claim, headers=device).json() is None
    created = client.post('/api/inspections', headers=device, json=body).json()['inspection_id']
    client.post(f'/api/inspections/{created}/image', headers={**device, 'Content-Type':'image/jpeg'}, content=jpeg())
    report = f"/api/station/devices/safebox-01/sessions/{s['session_id']}/result"
    assert client.post(report, headers=device, json={'inspection_id':created}).status_code == 200
    result = client.get(path, headers=auth).json()
    assert result['state'] == 'done'
    assert result['inspection']['status'] == 'compliant'
    client.delete(path, headers=auth)
    assert client.get(path, headers=auth).status_code == 410
    station._sessions.clear(); preview._sessions.clear()


def test_station_cancel_and_expire_do_not_create_inspection(client, auth, device, monkeypatch):
    from app.routes import station
    from app.services import preview
    station._sessions.clear(); preview._sessions.clear()
    setup_worker(client, auth, device); add_rule(client, auth, ['helmet'])
    client.post('/api/devices/safebox-01/heartbeat', headers=device, json={'preview_supported':True})
    clock = [100.0]
    monkeypatch.setattr(station, 'monotonic', lambda: clock[0])
    body={'device_id':'safebox-01','nfc_id':'ABC123'}
    s=client.post('/api/station/sessions',headers=auth,json=body).json()
    client.delete('/api/station/sessions/'+s['session_id'],headers=auth)
    assert client.post('/api/station/devices/safebox-01/claim',headers=device).json() is None
    s=client.post('/api/station/sessions',headers=auth,json=body).json()
    clock[0]+=121
    assert client.get('/api/station/sessions/'+s['session_id'],headers=auth).status_code==410
    assert client.get('/api/devices/safebox-01/preview-command',headers=device).json() is None
    assert client.get('/api/inspections',headers=auth).json()==[]
    station._sessions.clear(); preview._sessions.clear()


def scan_cut_jpeg():
    """SOI/EOI intact but the entropy data stops halfway, like a glitched camera frame."""
    output = BytesIO()
    Image.effect_noise((320, 240), 60).convert("RGB").save(output, "JPEG", quality=90)
    data = output.getvalue()
    return data[:len(data) // 2] + b"\xff\xd9"


def test_nfc_id_is_canonical(client, auth, device):
    assert client.post("/api/devices/safebox-01/heartbeat", headers=device, json={}).status_code == 200
    employee = client.post("/api/employees", headers=auth, json={
        "name": "Mifare", "nfc_id": " 04:a3:1b:2c ", "role": "Eletricista", "sector": "Manutenção",
    })
    assert employee.status_code == 201
    assert employee.json()["nfc_id"] == "04A31B2C"
    assert client.post("/api/employees", headers=auth, json={
        "name": "Duplicado", "nfc_id": "04-A3-1B-2C", "role": "Eletricista", "sector": "Manutenção",
    }).status_code == 409
    assert client.post("/api/employees", headers=auth, json={
        "name": "Vazio", "nfc_id": " : ", "role": "Eletricista", "sector": "Manutenção",
    }).status_code == 422
    assert client.get("/api/employees/nfc/04a31b2c", headers=device).json()["id"] == employee.json()["id"]
    add_rule(client, auth, ["helmet"])
    created = client.post("/api/inspections", headers=device, json={"device_id": "safebox-01", "nfc_id": "04 a3 1b 2c"})
    assert created.status_code == 201
    active = client.get("/api/devices/safebox-01/active-inspection", headers=device).json()
    assert active["employee"]["nfc_id"] == "04A31B2C"


def test_jpeg_with_missing_scan_data_is_rejected(client, auth, device):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])
    inspection_id = client.post("/api/inspections", headers=device,
                                json={"device_id": "safebox-01", "nfc_id": "ABC123"}).json()["inspection_id"]
    upload = f"/api/inspections/{inspection_id}/image"
    headers = {**device, "Content-Type": "image/jpeg"}
    rejected = client.post(upload, headers=headers, content=scan_cut_jpeg())
    assert rejected.status_code == 422
    assert "incompleta" in rejected.json()["detail"]
    assert client.get(f"/api/inspections/{inspection_id}", headers=auth).json()["status"] == "pending"
    assert client.post(upload, headers=headers, content=jpeg()).status_code == 200


def test_timestamps_carry_utc_offset(client, auth, device):
    heartbeat = client.post("/api/devices/safebox-01/heartbeat", headers=device, json={}).json()
    assert heartbeat["last_seen"].endswith(("Z", "+00:00"))
    assert client.get("/api/devices", headers=auth).json()[0]["created_at"].endswith(("Z", "+00:00"))
    assert client.get("/api/inspections?date_from=2000-01-01&date_to=2999-12-31", headers=auth).status_code == 200


def test_station_reports_pending_upload_as_error(client, auth, device):
    from app.routes import station
    from app.services import preview
    station._sessions.clear(); preview._sessions.clear()
    setup_worker(client, auth, device); add_rule(client, auth, ['helmet'])
    client.post('/api/devices/safebox-01/heartbeat', headers=device, json={'preview_supported': True})
    body = {'device_id': 'safebox-01', 'nfc_id': 'abc123'}
    s = client.post('/api/station/sessions', headers=auth, json=body).json()
    assert s['nfc_id'] == 'ABC123'
    frame = f"/api/devices/safebox-01/preview/{s['preview_session_id']}/frame"
    client.post(frame, headers={**device, 'Content-Type': 'image/jpeg'}, content=jpeg())
    client.post('/api/station/sessions/' + s['session_id'] + '/capture', headers=auth)
    client.post('/api/station/devices/safebox-01/claim', headers=device)
    created = client.post('/api/inspections', headers=device, json=body).json()['inspection_id']
    report = f"/api/station/devices/safebox-01/sessions/{s['session_id']}/result"
    reported = client.post(report, headers=device, json={'inspection_id': created}).json()
    assert reported['state'] == 'error'
    assert f'#{created}' in reported['error']
    assert client.get(f'/api/inspections/{created}', headers=auth).json()['status'] == 'pending'
    station._sessions.clear(); preview._sessions.clear()


def test_mqtt_publish_does_not_wait_for_an_offline_broker():
    import time
    from app.services.mqtt import MQTTPublisher
    publisher = MQTTPublisher()
    started = time.perf_counter()
    assert publisher.publish("safebox/x/status", {"status": "online"}) is False
    assert time.perf_counter() - started < 0.1


def test_station_tracks_linked_inspection_without_result_report(client, auth, device, monkeypatch):
    setup_worker(client, auth, device)
    add_rule(client, auth, ["helmet"])
    client.post("/api/devices/safebox-01/heartbeat", headers=device, json={"preview_supported": True})
    body = {"device_id": "safebox-01", "nfc_id": "ABC123"}
    session = client.post("/api/station/sessions", headers=auth, json=body).json()
    path = f"/api/station/sessions/{session['session_id']}"
    assert 0 < session["preview_remaining_ms"] <= 30000
    jpeg_headers = {**device, "Content-Type": "image/jpeg"}
    frame = f"/api/devices/safebox-01/preview/{session['preview_session_id']}/frame"
    assert client.post(frame, headers=jpeg_headers, content=jpeg()).status_code == 200
    assert client.post(path + "/capture", headers=auth).json()["preview_remaining_ms"] == 0
    claim = "/api/station/devices/safebox-01/claim"
    command = client.post(claim, headers=device).json()
    assert client.post(claim + "?recover=true", headers=device).json() == command
    body["station_session_id"] = command["session_id"]
    created = client.post("/api/inspections", headers=device, json=body).json()
    assert client.post("/api/inspections", headers=device, json=body).json() == created
    assert client.get(path, headers=auth).json()["inspection"]["status"] == "pending"

    started, resume = Event(), Event()

    class SlowProvider(MockVisionProvider):
        def analyze(self, image):
            started.set()
            assert resume.wait(10)
            return super().analyze(image)

    app.dependency_overrides[get_vision_provider] = lambda: SlowProvider(["helmet", "person"])
    with ThreadPoolExecutor() as executor:
        upload = executor.submit(client.post, f"/api/inspections/{created['inspection_id']}/image",
                                 headers=jpeg_headers, content=jpeg())
        try:
            assert started.wait(5)
            running = executor.submit(client.get, path, headers=auth).result(timeout=5).json()
            assert running["inspection"]["status"] == "processing"
            cutoff = utcnow() + timedelta(seconds=121)
            monkeypatch.setattr("app.services.inspection.utcnow", lambda: cutoff)
            current = client.get("/api/devices/safebox-01/active-inspection", headers=device).json()
            assert current["status"] == "processing"
        finally:
            resume.set()
        assert upload.result(timeout=5).status_code == 200

    result = client.get(path, headers=auth).json()
    assert result["state"] == "done"
    assert result["inspection"]["status"] == "compliant"
    assert result["inspection"]["detected_ppe"] == ["helmet"]
    assert [d["label"] for d in result["inspection"]["detections"]] == ["helmet", "person"]
    assert client.delete(path, headers=auth).status_code == 204
