from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..audit import audit
from ..db import get_db
from ..models import AppUser
from ..security import create_token, current_user, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: int
    email: str
    role: str


class LoginOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


@router.post("/login", response_model=LoginOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.query(AppUser).filter(AppUser.email == body.email.strip().lower()).one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(401, "Invalid email or password")
    audit(db, user.id, "login", "app_user", user.id)
    db.commit()
    return LoginOut(access_token=create_token(user), user=UserOut(id=user.id, email=user.email, role=user.role))


@router.get("/me", response_model=UserOut)
def me(user: AppUser = Depends(current_user)):
    return UserOut(id=user.id, email=user.email, role=user.role)
