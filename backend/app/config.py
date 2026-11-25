import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./data/safebox.db")
    mqtt_host: str = os.getenv("MQTT_HOST", "localhost")
    mqtt_port: int = int(os.getenv("MQTT_PORT", "1883"))
    mqtt_username: str | None = os.getenv("MQTT_USERNAME") or None
    mqtt_password: str | None = os.getenv("MQTT_PASSWORD") or None
    vision_provider: str = os.getenv("VISION_PROVIDER", "mock")
    vision_url: str = os.getenv("VISION_URL", "http://vision:8001")
    vision_timeout_seconds: float = float(os.getenv("VISION_TIMEOUT_SECONDS", "30"))
    mock_detected_ppe: str = os.getenv("MOCK_DETECTED_PPE", "helmet,vest")
    admin_username: str = os.getenv("ADMIN_USERNAME", "admin")
    admin_password: str = os.getenv("ADMIN_PASSWORD", "admin")
    jwt_secret: str = os.getenv("JWT_SECRET", "change-me")
    device_key: str = os.getenv("DEVICE_KEY", "change-device-key")
    image_retention_minutes: int = int(os.getenv("IMAGE_RETENTION_MINUTES", "5"))
    device_online_seconds: int = int(os.getenv("DEVICE_ONLINE_SECONDS", "120"))
    max_image_bytes: int = int(os.getenv("MAX_IMAGE_BYTES", str(5 * 1024 * 1024)))
    seed_demo: bool = os.getenv("SEED_DEMO", "false").lower() == "true"
    dev_mqtt_log_limit: int = max(1, int(os.getenv("DEV_MQTT_LOG_LIMIT", "200")))
    dev_max_images: int = max(1, int(os.getenv("DEV_MAX_IMAGES", "20")))
    dev_image_retention_minutes: int = max(1, int(os.getenv("DEV_IMAGE_RETENTION_MINUTES", "10")))


settings = Settings()
