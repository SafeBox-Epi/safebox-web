"""In-memory MQTT monitor for the always available development area."""

import logging
import threading
from collections import deque
from datetime import datetime, timezone

import paho.mqtt.client as mqtt

from ..config import settings

logger = logging.getLogger(__name__)


class DebugMQTTMonitor:
    def __init__(self):
        self._messages = deque(maxlen=settings.dev_mqtt_log_limit)
        self._lock = threading.Lock()
        self._client: mqtt.Client | None = None
        self._next_id = 1
        self.connected = False
        self.last_connection: str | None = None
        self.last_message: str | None = None

    def start(self):
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        if settings.mqtt_username:
            client.username_pw_set(settings.mqtt_username, settings.mqtt_password)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        try:
            client.connect_async(settings.mqtt_host, settings.mqtt_port, keepalive=30)
            client.loop_start()
            self._client = client
        except (OSError, RuntimeError) as exc:
            logger.warning("Monitor MQTT de desenvolvimento indisponível: %s", exc)

    def stop(self):
        if self._client:
            self._client.disconnect()
            self._client.loop_stop()
            self._client = None

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        with self._lock:
            self.connected = not reason_code.is_failure
            if self.connected:
                self.last_connection = datetime.now(timezone.utc).isoformat()
        if self.connected:
            client.subscribe("safebox/#", qos=0)

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        with self._lock:
            self.connected = False

    def _on_message(self, client, userdata, message):
        timestamp = datetime.now(timezone.utc).isoformat()
        payload = message.payload.decode("utf-8", errors="replace")
        with self._lock:
            self._messages.appendleft({"id": self._next_id, "timestamp": timestamp,
                                       "topic": message.topic, "payload": payload})
            self._next_id += 1
            self.last_message = timestamp

    def status(self) -> dict:
        with self._lock:
            return {"connected": self.connected, "host": settings.mqtt_host,
                    "port": settings.mqtt_port, "last_connection": self.last_connection,
                    "last_message": self.last_message, "message_count": len(self._messages)}

    def messages(self) -> list[dict]:
        with self._lock:
            return list(self._messages)


debug_mqtt_monitor = DebugMQTTMonitor()
