import logging

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from config import settings
from database import get_db
from models import User
from services import mailer, rate_limit
from schemas import UserRegister
from security import (
    authenticate_user,
    clear_auth_cookie,
    create_access_token,
    create_reset_token,
    decode_reset_token,
    hash_password,
    set_auth_cookie,
)
from templates_env import templates

logger = logging.getLogger("mindstudy")

router = APIRouter(tags=["auth"])

MIN_PASSWORD_LENGTH = 8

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
    elif request.query_params.get("reset") == "1":
        notice = "رمز عبور شما تغییر کرد. با رمز جدید وارد شوید."
    elif request.query_params.get("loggedout") == "1":
        notice = "از حساب خود خارج شدید."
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


# --------------------------------------------------------------------------
# فراموشی رمز عبور
# --------------------------------------------------------------------------

GENERIC_RESET_NOTICE = (
    "اگر این ایمیل در سیستم ثبت شده باشد، لینک تعیین رمز جدید برای آن ارسال شد. "
    "صندوق ورودی و پوشهٔ اسپم را ببینید."
)


@router.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request, db: Session = Depends(get_db)):
    from security import get_current_user_optional

    if get_current_user_optional(request, db):
        return RedirectResponse("/dashboard", status_code=status.HTTP_303_SEE_OTHER)
    return templates.TemplateResponse(
        request, "forgot_password.html", {"mail_on": mailer.email_configured()}
    )


@router.post("/forgot-password", response_class=HTMLResponse)
def forgot_password_submit(
    request: Request,
    email: str = Form(...),
    db: Session = Depends(get_db),
):
    allowed, retry_after = rate_limit.guard_password_reset(request, email)
    if not allowed:
        minutes = max(1, retry_after // 60)
        return templates.TemplateResponse(
            request,
            "forgot_password.html",
            {
                "mail_on": mailer.email_configured(),
                "email": email,
                "error": f"تعداد درخواست‌ها زیاد بود. حدود {minutes} دقیقه دیگر تلاش کنید.",
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )

    user = db.scalars(
        select(User).where(func.lower(User.email) == email.strip().lower())
    ).first()

    if user is not None:
        token = create_reset_token(user.id, user.token_version)
        link = mailer.build_reset_link(str(request.base_url), token)
        sent = mailer.send_email(
            user.email,
            "تعیین رمز جدید MindStudy",
            mailer.reset_message(link, settings.reset_token_minutes),
        )
        if not sent:
            # No SMTP on this deployment: the link goes to the app log so the
            # owner can still hand it to the user. Never to the browser.
            logger.warning(
                "reset link for user=%s (mail not sent): %s", user.username, link
            )

    return templates.TemplateResponse(
        request,
        "forgot_password.html",
        {
            "mail_on": mailer.email_configured(),
            "notice": GENERIC_RESET_NOTICE,
            "email": email,
        },
    )


@router.get("/reset-password", response_class=HTMLResponse)
def reset_password_page(request: Request, token: str = "", db: Session = Depends(get_db)):
    user = _user_for_reset_token(db, token)
    if user is None:
        return templates.TemplateResponse(
            request,
            "reset_password.html",
            {
                "error": "این لینک نامعتبر است یا منقضی شده. یک لینک تازه بگیرید.",
                "token": token,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return templates.TemplateResponse(
        request, "reset_password.html", {"token": token, "username": user.username}
    )


@router.post("/reset-password", response_class=HTMLResponse)
def reset_password_submit(
    request: Request,
    token: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    user = _user_for_reset_token(db, token)
    if user is None:
        return templates.TemplateResponse(
            request,
            "reset_password.html",
            {
                "error": "این لینک نامعتبر است یا منقضی شده. یک لینک تازه بگیرید.",
                "token": token,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if len(password) < MIN_PASSWORD_LENGTH:
        return templates.TemplateResponse(
            request,
            "reset_password.html",
            {
                "error": f"رمز عبور باید حداقل {MIN_PASSWORD_LENGTH} کاراکتر باشد.",
                "token": token,
                "username": user.username,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if password != confirm_password:
        return templates.TemplateResponse(
            request,
            "reset_password.html",
            {
                "error": "تکرار رمز عبور با رمز عبور یکسان نیست.",
                "token": token,
                "username": user.username,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    user.password_hash = hash_password(password)
    # A new version invalidates every existing session and this very token,
    # so the same link cannot be replayed.
    user.token_version = (user.token_version or 1) + 1
    db.add(user)
    db.commit()

    rate_limit.clear_login_attempts(user.username)
    rate_limit.clear_login_attempts(user.email)

    response = RedirectResponse("/login?reset=1", status_code=status.HTTP_303_SEE_OTHER)
    clear_auth_cookie(response)
    return response


def _user_for_reset_token(db: Session, token: str) -> User | None:
    decoded = decode_reset_token(token)
    if decoded is None:
        return None
    user_id, token_version = decoded
    user = db.get(User, user_id)
    if user is None or (user.token_version or 1) != token_version:
        return None
    return user
