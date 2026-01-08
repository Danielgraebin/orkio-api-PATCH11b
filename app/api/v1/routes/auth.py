from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, SecretStr
import time, jwt
from app.core.config import settings

router = APIRouter(prefix="/auth", tags=["auth"])

class LoginIn(BaseModel):
    # MVP: não valida contra DB. Só exige campos não vazios.
    email: str
    password: SecretStr
    code: str | None = None

class TokenOut(BaseModel):
    access_token: str

@router.post("/login", response_model=TokenOut)
def login(b: LoginIn):
    if not b.email or not b.password.get_secret_value():
        raise HTTPException(status_code=400, detail="Credenciais inválidas")

    now = int(time.time())
    exp = now + int(settings.ACCESS_TOKEN_EXPIRE_MINUTES) * 60
    payload = {"sub": str(b.email), "iat": now, "exp": exp}

    token = jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)
    return {"access_token": token}
