"""Password hashing, JWT sessions and the role-aware auth dependency.

v1 has a single role (admin). `require_role` exists so new roles can be added later
without touching the routers: routers depend on `current_user` / `require_role("admin")`.
"""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AppUser, Portal

_bearer = HTTPBearer(auto_error=False)


def hash_password(pw: str) -> str:
    return bcrypt.hashpw(pw.encode(), bcrypt.gensalt()).decode()


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(pw.encode(), hashed.encode())
    except ValueError:
        return False


def hash_api_key(key: str) -> str:
    s = get_settings()
    return hmac.new(s.secret_key.encode(), key.encode(), hashlib.sha256).hexdigest()


def create_token(user: AppUser) -> str:
    s = get_settings()
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "role": user.role,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=s.jwt_expiry_minutes),
    }
    return jwt.encode(payload, s.secret_key, algorithm="HS256")


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> AppUser:
    if creds is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    try:
        payload = jwt.decode(creds.credentials, get_settings().secret_key, algorithms=["HS256"])
    except jwt.PyJWTError as e:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid token") from e
    user = db.get(AppUser, int(payload["sub"]))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown user")
    return user


def require_role(*roles: str):
    def dep(user: AppUser = Depends(current_user)) -> AppUser:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Insufficient role")
        return user

    return dep


admin_required = require_role("admin")


def portal_from_api_key(
    portal_code: str, x_api_key: str | None = Header(default=None), db: Session = Depends(get_db)
) -> Portal:
    portal = db.query(Portal).filter(Portal.code == portal_code.upper()).one_or_none()
    if portal is None:
        raise HTTPException(404, "Unknown portal")
    if not x_api_key or not portal.api_key_hash or not hmac.compare_digest(
        hash_api_key(x_api_key), portal.api_key_hash
    ):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    return portal
