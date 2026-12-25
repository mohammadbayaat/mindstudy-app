from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import User

BCRYPT_MAX_BYTES = 72

def hash_password(password: str) -> str:
    pw = password.encode("utf-8")[:BCRYPT_MAX_BYTES]
    return bcrypt.hashpw(pw, bcrypt.gensalt(rounds=12)).decode("utf-8")

def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8")[:BCRYPT_MAX_BYTES], password_hash.encode("utf-8"))
    except ValueError:
        return False

def create_access_token(user_id: int, token_version: int = 1) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)

def decode_access_token(token: str) -> tuple[int, int] | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
        return int(payload["sub"]), int(payload.get("ver", 1))
    except (jwt.PyJWTError, KeyError, ValueError):
        return None

def create_reset_token(user_id: int, token_version: int = 1) -> str:
    """A short-lived, single-purpose token for the forgot-password flow."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "ver": token_version,
        "scope": "pwreset",
        "iat": now,
        "exp": now + timedelta(minutes=settings.reset_token_minutes),
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.jwt_algorithm)

def decode_reset_token(token: str) -> tuple[int, int] | None:
    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError:
        return None
    if payload.get("scope") != "pwreset":
        return None
    try:
        return int(payload["sub"]), int(payload.get("ver", 1))
    except (KeyError, ValueError):
        return None

def get_token_from_request(request: Request) -> str | None:
    token = request.cookies.get(settings.cookie_name)
    if token:
        return token
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header.removeprefix("Bearer ").strip()
    return None

def get_current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = get_token_from_request(request)
    if not token:
        return None
    decoded = decode_access_token(token)
    if decoded is None:
        return None

    user_id, token_version = decoded
    user = db.get(User, user_id)
    if user is None:
        return None
    if token_version != user.token_version:
        return None
    return user

def get_current_user(
    request: Request, db: Session = Depends(get_db)
) -> User:
    user = get_current_user_optional(request, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": f"/login?next={request.url.path}"},
        )
    return user

def get_current_user_api(
    request: Request, db: Session = Depends(get_db)
) -> User:
    user = get_current_user_optional(request, db)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="برای استفاده از این بخش باید وارد حساب شوید.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user

def authenticate_user(db: Session, identifier: str, password: str) -> User | None:
    ident = identifier.strip().lower()
    stmt = select(User).where(or_(User.username == ident, User.email == ident))
    user = db.scalars(stmt).first()
    if user and verify_password(password, user.password_hash):
        return user
    return None

def set_auth_cookie(response, token: str) -> None:
    response.set_cookie(
        key=settings.cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,
        max_age=settings.access_token_expire_minutes * 60,
        path="/",
    )

def clear_auth_cookie(response) -> None:
    response.delete_cookie(settings.cookie_name, path="/")
