"""Run one ESP-like HTTP inspection; optionally listen for the MQTT result."""
import argparse
import json
import threading
import time
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from PIL import Image


def request(base: str, path: str, key: str, body: bytes | None = None, content_type: str = "application/json"):
    headers = {"X-Device-Key": key}
    if body is not None:
        headers["Content-Type"] = content_type
    try:
        with urlopen(Request(base + path, data=body, headers=headers, method="POST" if body is not None else "GET"), timeout=15) as response:
            data = response.read()
            return json.loads(data) if response.headers.get_content_type() == "application/json" else data
    except HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}: {exc.read().decode()}") from exc
    except URLError as exc:
        raise SystemExit(f"Conexão falhou: {exc.reason}") from exc


def sample_jpeg() -> bytes:
    output = BytesIO()
    Image.new("RGB", (640, 480), color=(207, 221, 225)).save(output, format="JPEG")
    return output.getvalue()


def main():
    parser = argparse.ArgumentParser(description="Simula um ciclo do SafeBox ESP32")
    parser.add_argument("--url", default="http://localhost:8000")
    parser.add_argument("--device", default="safebox-01")
    parser.add_argument("--nfc", default="ABC123")
    parser.add_argument("--key", default="change-device-key")
    parser.add_argument("--image", type=Path, help="JPEG para enviar; usa imagem de exemplo quando omitido")
    parser.add_argument("--output", type=Path, default=Path("annotated-simulation.jpg"))
    parser.add_argument("--mqtt", action="store_true", help="Também escuta o resultado MQTT")
    parser.add_argument("--mqtt-host", default="localhost")
    parser.add_argument("--mqtt-port", type=int, default=1883)
    args = parser.parse_args()
    base = args.url.rstrip("/")
    received = threading.Event()
    client = None
    if args.mqtt:
        import paho.mqtt.client as mqtt
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client.on_message = lambda _, __, message: (print("MQTT:", message.payload.decode()), received.set())
        client.connect(args.mqtt_host, args.mqtt_port)
        client.subscribe(f"safebox/{args.device}/inspection/result", qos=1)
        client.loop_start()
    try:
        heartbeat = request(base, f"/api/devices/{args.device}/heartbeat", args.key, b"{}")
        print("Heartbeat:", heartbeat["status"])
        created = request(base, "/api/inspections", args.key,
                          json.dumps({"device_id": args.device, "nfc_id": args.nfc}).encode())
        print("Inspeção criada:", created)
        image = args.image.read_bytes() if args.image else sample_jpeg()
        result = request(base, f"/api/inspections/{created['inspection_id']}/image", args.key, image, "image/jpeg")
        print("Resultado:", json.dumps(result, ensure_ascii=False, indent=2))
        if args.mqtt:
            received.wait(3)
            if not received.is_set():
                print("Nenhum resultado MQTT recebido em 3 segundos")
        if result.get("annotated_image_url"):
            args.output.write_bytes(request(base, result["annotated_image_url"], args.key))
            print("Imagem anotada:", args.output)
    finally:
        if client:
            client.disconnect()
            client.loop_stop()


if __name__ == "__main__":
    main()
