from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import User
from security import (
    create_access_token,
    get_current_user,
    hash_password,
    set_auth_cookie,
    verify_password,
)
from templates_env import templates

router = APIRouter(tags=["settings"])

EMAIL_REQUIRED = r"^[^@\s]+@[^@\s]+\.[a-zA-Z]{2,}$"

@router.get("/settings", response_class=HTMLResponse)
def settings_page(
    request: Request,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return templates.TemplateResponse(
        request,
        "settings.html",
        {
            "user": user,
            "active": "settings",
            "saved": request.query_params.get("saved"),
            "error": request.query_params.get("error"),
        },
    )

@router.post("/settings/profile")
def update_profile(
    full_name: str = Form(""),
    email: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    email = email.strip().lower()
    import re

    if not re.match(EMAIL_REQUIRED, email):
        return RedirectResponse("/settings?error=email", status_code=303)

    taken = db.scalars(select(User).where(User.email == email, User.id != user.id)).first()
    if taken:
        return RedirectResponse("/settings?error=email_taken", status_code=303)

    user.email = email
    user.full_name = full_name.strip()[:120] or None
    db.commit()
    return RedirectResponse("/settings?saved=profile", status_code=303)

@router.post("/settings/password")
def change_password(
    current_password: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    if not verify_password(current_password, user.password_hash):
        return RedirectResponse("/settings?error=current", status_code=303)
    if new_password != confirm_password:
        return RedirectResponse("/settings?error=mismatch", status_code=303)
    if len(new_password) < 8 or len(new_password.encode("utf-8")) > 72:
        return RedirectResponse("/settings?error=weak", status_code=303)
    if verify_password(new_password, user.password_hash):
        return RedirectResponse("/settings?error=same", status_code=303)

    user.password_hash = hash_password(new_password)
    user.token_version = (user.token_version or 1) + 1
    db.commit()

    response = RedirectResponse("/settings?saved=password", status_code=303)
    set_auth_cookie(response, create_access_token(user.id, user.token_version))
    return response
