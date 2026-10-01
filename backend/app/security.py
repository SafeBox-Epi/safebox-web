import hmac
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .config import settings

bearer = HTTPBearer(auto_error=False)


def login(username: str, password: str) -> str | None:
    if not (hmac.compare_digest(username, settings.admin_username) and
            hmac.compare_digest(password, settings.admin_password)):
        return None
    return jwt.encode(
        {"sub": username, "exp": datetime.now(timezone.utc) + timedelta(hours=8)},
        settings.jwt_secret, algorithm="HS256",
    )


def require_admin(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
    if credentials is None:
        raise HTTPException(401, "Autenticação administrativa necessária")
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=["HS256"])
        if payload.get("sub") != settings.admin_username:
            raise ValueError("Usuário inválido")
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(401, "Token inválido ou expirado") from None


def require_device(x_device_key: str | None = Header(default=None)):
    if x_device_key is None or not hmac.compare_digest(x_device_key, settings.device_key):
        raise HTTPException(401, "Chave do dispositivo inválida")


def require_admin_or_device(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    x_device_key: str | None = Header(default=None),
):
    if x_device_key is not None and hmac.compare_digest(x_device_key, settings.device_key):
        return
    require_admin(credentials)


def require_device_or_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    x_device_key: str | None = Header(default=None),
):
    if x_device_key is not None and hmac.compare_digest(x_device_key, settings.device_key):
        return
    if credentials is not None:
        require_admin(credentials)
        return
    raise HTTPException(401, "Chave do dispositivo inválida")
