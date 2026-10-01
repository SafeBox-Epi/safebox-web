from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..security import login

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginInput(BaseModel):
    username: str
    password: str


@router.post("/login")
def login_route(body: LoginInput):
    token = login(body.username, body.password)
    if token is None:
        raise HTTPException(401, "Credenciais inválidas")
    return {"access_token": token, "token_type": "bearer"}
