import secrets

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import create_access_token, require_admin_api_key
from app.models.portfolio import AdminUser
from app.services.portfolio_seed import hash_password

router = APIRouter()


class LoginRequest(BaseModel):
    email: str | None = None
    username: str | None = None
    password: str


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    if settings.admin_api_key and secrets.compare_digest(payload.password, settings.admin_api_key):
        return {"access_token": create_access_token(), "token_type": "bearer"}

    identifier = (payload.email or payload.username or "").strip().lower()
    if identifier:
        try:
            user = (
                db.query(AdminUser)
                .filter(func.lower(AdminUser.email) == identifier, AdminUser.active.is_(True))
                .first()
            )
            if user and user.password_hash:
                candidate_hash = hash_password(payload.password)
                if secrets.compare_digest(user.password_hash, candidate_hash):
                    return {"access_token": create_access_token(), "token_type": "bearer"}
        except Exception:
            pass

    if not settings.admin_api_key:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "La protección administrativa no está configurada",
        )
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Credenciales incorrectas")


@router.post("/verify")
def verify_admin(_: None = Depends(require_admin_api_key)):
    return {"authenticated": True}
