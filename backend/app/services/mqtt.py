import json
import logging

import paho.mqtt.client as mqtt

from ..config import settings

logger = logging.getLogger(__name__)


def publish(topic: str, payload: dict | str) -> bool:
    """Best effort: database writes remain valid if the broker is offline."""
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    try:
        client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=10)
        client.loop_start()
        info = client.publish(topic, payload if isinstance(payload, str) else json.dumps(payload), qos=1)
        info.wait_for_publish(timeout=2)
        client.disconnect()
        client.loop_stop()
        return info.is_published()
    except (OSError, RuntimeError, ValueError) as exc:
        logger.warning("MQTT indisponível em %s: %s", topic, exc)
        try:
            client.disconnect()
            client.loop_stop()
        except Exception:
            pass
        return False
