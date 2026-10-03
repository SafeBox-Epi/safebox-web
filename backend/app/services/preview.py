"""Short-lived camera previews, held only in RAM (single API worker)."""
from dataclasses import dataclass
from threading import RLock
from time import monotonic
from uuid import uuid4

from fastapi import HTTPException

DURATION_SECONDS = 30
MAX_SESSIONS = 4
_lock = RLock()
_capabilities: dict[str, bool] = {}


@dataclass
class Session:
    id: str
    expires: float
    frame: bytes | None = None
    received: float = 0
    frame_count: int = 0


_sessions: dict[str, Session] = {}


def capability(device_id: str, enabled: bool | None = None) -> bool:
    with _lock:
        if enabled is not None:
            _capabilities[device_id] = enabled
        return _capabilities.get(device_id, False)


def _cleanup():
    for key in list(_sessions):
        if _sessions[key].expires <= monotonic():
            del _sessions[key]


def start(device_id: str) -> dict:
    with _lock:
        _cleanup()
        if device_id in _sessions:
            raise HTTPException(409, "Já existe uma prévia nesta estação. Aguarde até 30 segundos.")
        if len(_sessions) >= MAX_SESSIONS:
            raise HTTPException(503, "Limite de prévias atingido. Tente novamente em alguns segundos.")
        session = Session(uuid4().hex, monotonic() + DURATION_SECONDS)
        _sessions[device_id] = session
        return {"session_id": session.id, "duration_seconds": DURATION_SECONDS}


def command(device_id: str) -> dict | None:
    with _lock:
        _cleanup()
        session = _sessions.get(device_id)
        if not session:
            return None
        return {"session_id": session.id, "frame_count": session.frame_count, "remaining_ms": max(0, int((session.expires - monotonic()) * 1000))}


def stop(device_id: str, session_id: str | None = None):
    with _lock:
        session = _sessions.get(device_id)
        if session and (session_id is None or session.id == session_id):
            del _sessions[device_id]


def put_frame(device_id: str, session_id: str, image: bytes):
    with _lock:
        session = _require(device_id, session_id)
        session.frame = image
        session.received = monotonic()
        session.frame_count += 1


def _require(device_id: str, session_id: str) -> Session:
    _cleanup()
    session = _sessions.get(device_id)
    if not session or session.id != session_id:
        raise HTTPException(410, "Prévia encerrada. Inicie novamente se necessário.")
    return session


def frame(device_id: str, session_id: str) -> bytes | None:
    with _lock:
        session = _require(device_id, session_id)
        # Never present a frozen old image as a current camera view.
        return session.frame if monotonic() - session.received < 3 else None
