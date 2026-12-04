from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from database import get_db
from models import User
from services import rate_limit
from schemas import UserRegister
from security import (
    authenticate_user,
    clear_auth_cookie,
    create_access_token,
    hash_password,
    set_auth_cookie,
)
from templates_env import templates

router = APIRouter(tags=["auth"])

@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request, db: Session = Depends(get_db)):
    from security import get_current_user_optional

    if get_current_user_optional(request, db):
        return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(request, "register.html", {})

@router.post("/register", response_class=HTMLResponse)
def register_submit(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    full_name: str = Form(""),
    db: Session = Depends(get_db),
):
    form_data = {"username": username, "email": email, "full_name": full_name}

    allowed, retry_after = rate_limit.guard_register(request)
    if not allowed:
        return templates.TemplateResponse(
            request,
            "register.html",
            {
                "error": "تعداد ثبت‌نام‌های این دستگاه زیاد بود. کمی بعد دوباره تلاش کنید.",
                "form": form_data,
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    if password != confirm_password:
        return templates.TemplateResponse(
            request,
            "register.html",
            {"error": "تکرار رمز عبور با رمز عبور یکسان نیست.", "form": form_data},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        payload = UserRegister(
            username=username, email=email, password=password, full_name=full_name or None
        )
    except ValueError as exc:
        message = _first_pydantic_message(exc)
        return templates.TemplateResponse(
            request,
            "register.html",
            {"error": message, "form": form_data},
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    exists = db.scalars(
        select(User).where(or_(User.username == payload.username, User.email == payload.email))
    ).first()
    if exists:
        return templates.TemplateResponse(
            request,
            "register.html",
            {
                "error": "این نام کاربری یا ایمیل قبلا ثبت شده است.",
                "form": form_data,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    user = User(
        username=payload.username,
        email=payload.email,
        password_hash=hash_password(payload.password),
        full_name=payload.full_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    # Deliberate: registration does not sign the user in. They go to the login page
    # and enter the username/password they just chose.
    return RedirectResponse("/login?registered=1", status_code=status.HTTP_303_SEE_OTHER)

@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request, db: Session = Depends(get_db)):
    from security import get_current_user_optional

    if get_current_user_optional(request, db):
        return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    notice = None
    if request.query_params.get("registered") == "1":
        notice = "حساب شما ساخته شد. حالا با نام کاربری و رمز خودتان وارد شوید."
    return templates.TemplateResponse(
        request,
        "login.html",
        {
            "next": request.query_params.get("next", "/dashboard"),
            "notice": notice,
        },
    )

@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    identifier: str = Form(...),
    password: str = Form(...),
    next: str = Form("/dashboard"),
    db: Session = Depends(get_db),
):
    allowed, retry_after = rate_limit.guard_login(request, identifier)
    if not allowed:
        minutes = max(1, retry_after // 60)
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "error": f"تلاش‌های ناموفق زیاد بود. لطفا {minutes} دقیقه دیگر دوباره تلاش کنید.",
                "identifier": identifier,
                "next": next,
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    user = authenticate_user(db, identifier, password)
    if user is None:
        return templates.TemplateResponse(
            request,
            "login.html",
            {
                "error": "نام کاربری/ایمیل یا رمز عبور اشتباه است.",
                "identifier": identifier,
                "next": next,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    rate_limit.clear_login_attempts(identifier)

    target = next if next.startswith("/") and not next.startswith("//") else "/dashboard"
    response = RedirectResponse(target, status_code=status.HTTP_303_SEE_OTHER)
    set_auth_cookie(response, create_access_token(user.id, user.token_version))
    return response

@router.get("/logout")
@router.post("/logout")
def logout():
    response = RedirectResponse("/login", status_code=status.HTTP_303_SEE_OTHER)
    clear_auth_cookie(response)
    return response

def _first_pydantic_message(exc: Exception) -> str:
    mapping = {
        "username": "نام کاربری باید ۳ تا ۳۰ کاراکتر و فقط شامل حروف انگلیسی، عدد، نقطه و زیرخط باشد.",
        "email": "ایمیل وارد‌شده معتبر نیست.",
        "password": "رمز عبور باید حداقل ۸ کاراکتر باشد.",
        "full_name": "نام و نام خانوادگی بیش از حد طولانی است.",
    }
    text = str(exc)
    for field, message in mapping.items():
        if f"'{field}'" in text or f" {field}\n" in text or f"{field}\n" in text:
            return message
    return "اطلاعات وارد‌شده معتبر نیست. لطفا فیلدها را بررسی کنید."
