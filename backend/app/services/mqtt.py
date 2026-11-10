import json
import logging
import threading

import paho.mqtt.client as mqtt

from ..config import settings

logger = logging.getLogger(__name__)
PUBLISH_TIMEOUT_SECONDS = 2


class MQTTPublisher:
    """Persistent connection, kept by paho's network thread.

    Requests never wait for a TCP connect: while the broker is unreachable, publish()
    fails immediately and the result stays available over HTTP (best effort, no queue).
    """

    def __init__(self):
        self._client: mqtt.Client | None = None
        self._connected = threading.Event()

    def start(self):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if settings.mqtt_username:
            client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
        client.on_connect = self._on_connect
        client.on_disconnect = lambda *_: self._connected.clear()
        client.reconnect_delay_set(min_delay=1, max_delay=30)
        try:
            client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=30)
            client.loop_start()
            self._client = client
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("Publicador MQTT indisponível: %s", exc)

    def stop(self):
        if self._client:
            self._client.disconnect()
            self._client.loop_stop()
            self._client = None
        self._connected.clear()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            logger.warning("Broker MQTT recusou a conexão: %s", reason_code)
            self._connected.clear()
        else:
            self._connected.set()

    def publish(self, topic: str, payload: dict | str) -> bool:
        if self._client is None or not self._connected.is_set():
            logger.warning("MQTT indisponível; mensagem não publicada em %s", topic)
            return False
        try:
            info = self._client.publish(topic, payload if isinstance(payload, str) else json.dumps(payload), qos=1)
            info.wait_for_publish(timeout=PUBLISH_TIMEOUT_SECONDS)
            return info.is_published()
        except (OSError, RuntimeError, ValueError) as exc:
            logger.warning("Falha ao publicar em %s: %s", topic, exc)
            return False


mqtt_publisher = MQTTPublisher()


def publish(topic: str, payload: dict | str) -> bool:
    """Best effort: database writes remain valid if the broker is offline."""
    return mqtt_publisher.publish(topic, payload)
