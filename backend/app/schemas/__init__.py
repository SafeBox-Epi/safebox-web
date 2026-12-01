from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PPE_ITEMS = ("helmet", "vest", "glasses", "gloves", "boots", "mask")
NFC_SEPARATORS = str.maketrans("", "", ":- ")


def normalize_nfc(value: str) -> str:
    """Canonical badge id: uppercase hex without separators (04:a3:1b:2c -> 04A31B2C)."""
    return value.strip().translate(NFC_SEPARATORS).upper()


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class EmployeeInput(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    nfc_id: str = Field(min_length=1, max_length=100)
    role: str = Field(min_length=1, max_length=100)
    sector: str = Field(min_length=1, max_length=100)
    active: bool = True

    @field_validator("nfc_id")
    @classmethod
    def canonical_nfc(cls, value: str) -> str:
        value = normalize_nfc(value)
        if not value:
            raise ValueError("Informe o identificador NFC")
        return value


class EmployeeOut(EmployeeInput, ORMModel):
    id: int
    created_at: datetime


class DeviceOut(ORMModel):
    id: int
    device_id: str
    name: str
    last_seen: datetime | None
    status: str
    created_at: datetime


class RuleInput(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    role: str | None = None
    sector: str | None = None
    required_ppe: list[str] = Field(min_length=1)

    @field_validator("role", "sector")
    @classmethod
    def normalize_scope(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None

    @field_validator("required_ppe")
    @classmethod
    def valid_ppe(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)) or any(item not in PPE_ITEMS for item in value):
            raise ValueError(f"EPIs permitidos: {', '.join(PPE_ITEMS)}; sem duplicatas")
        return value

    @model_validator(mode="after")
    def valid_scope(self):
        if not self.role and not self.sector:
            raise ValueError("Informe função e/ou setor")
        return self


class RuleOut(RuleInput, ORMModel):
    id: int
    created_at: datetime
    updated_at: datetime


class InspectionCreate(BaseModel):
    device_id: str = Field(min_length=1)
    nfc_id: str = Field(min_length=1)
    station_session_id: str | None = Field(default=None, min_length=1, max_length=64)

    @field_validator("nfc_id")
    @classmethod
    def canonical_nfc(cls, value: str) -> str:
        return normalize_nfc(value)


class DetectionOut(BaseModel):
    label: str
    confidence: float
    bbox: tuple[int, int, int, int]


class InspectionOut(BaseModel):
    id: int
    employee: EmployeeOut
    device: DeviceOut
    timestamp: datetime
    status: Literal["pending", "processing", "compliant", "non_compliant", "error"]
    required_ppe: list[str]
    detected_ppe: list[str]
    missing_ppe: list[str]
    processing_time_ms: int | None
    error: str | None
    detections: list[DetectionOut]
    annotated_image_url: str | None
