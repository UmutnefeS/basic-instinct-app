from fastapi import APIRouter, Depends, HTTPException, Response, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..db import get_db
from ..config import get_settings
from ..auth import (
    request_login_code, verify_login_code, create_session, get_current_user,
    SESSION_COOKIE, ensure_user_defaults, allocate_mail_local_part
)
from ..models import User, TelegramLinkCode
import secrets

router = APIRouter(tags=["workspace"])
settings = get_settings()


class RequestCodeBody(BaseModel):
    phone: str


class VerifyCodeBody(BaseModel):
    phone: str
    code: str


class DevLoginBody(BaseModel):
    name: str | None = "Dev User"


class UpdateMeBody(BaseModel):
    display_name: str | None = None
    phone: str | None = None


@router.post("/auth/request-code")
def auth_request_code(body: RequestCodeBody, db: Session = Depends(get_db)):
    code = request_login_code(db, body.phone.strip(), settings.dev_login)
    # never return code except implicit in dev flow behavior? spec says 000000 if no SMS; keep silent
    return {"ok": True, "dev_login": False}


@router.post("/auth/verify")
def auth_verify(body: VerifyCodeBody, response: Response, db: Session = Depends(get_db)):
    user = verify_login_code(db, body.phone.strip(), body.code.strip())
    if not user:
        raise HTTPException(status_code=400, detail="Invalid code")
    sess = create_session(db, user)
    response.set_cookie(SESSION_COOKIE, sess.token, httponly=True, secure=True, samesite="lax", max_age=60 * 60 * 24 * 30)
    return {"ok": True, "token": sess.token, "user": {"id": user.id, "display_name": user.display_name}}


@router.post("/auth/dev-login")
def auth_dev_login(body: DevLoginBody, response: Response, db: Session = Depends(get_db)):
    raise HTTPException(status_code=403, detail="Geliştirme girişi kapalıdır.")
    if not settings.dev_login:
        raise HTTPException(status_code=403, detail="DEV_LOGIN disabled")
    user = db.execute(select(User).where(User.phone == "dev:+10000000000")).scalar_one_or_none()
    if not user:
        user = User(phone="dev:+10000000000", display_name=body.name or "Dev User")
        db.add(user)
        db.flush()
        from ..models import Preference
        db.add(Preference(user_id=user.id, data={}, connections_paused=False))
    ensure_user_defaults(db, user)
    db.commit()
    db.refresh(user)
    sess = create_session(db, user)
    response.set_cookie(SESSION_COOKIE, sess.token, httponly=True, secure=True, samesite="lax", max_age=60 * 60 * 24 * 30)
    return {"ok": True, "token": sess.token, "user": {"id": user.id, "display_name": user.display_name}}


@router.post("/auth/logout")
def auth_logout(response: Response):
    response.delete_cookie(SESSION_COOKIE)
    return {"ok": True}


@router.get("/me")
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ensure_user_defaults(db, user)
    agent_email = f"{user.email_local_part}@mail.{settings.app_domain}" if user.email_local_part else None
    return {
        "id": user.id,
        "display_name": user.display_name,
        "phone": user.phone,
        "telegram_username": user.telegram_username,
        "telegram_user_id": user.telegram_user_id,
        "telegram_linked": bool(user.telegram_chat_id),
        "agent_email": agent_email,
        "email_local_part": user.email_local_part,
        "connections_paused": bool(user.preferences.connections_paused) if user.preferences else False,
    }


@router.post("/me")
def update_me(body: UpdateMeBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.phone is not None:
        from ..auth import require_owner_phone
        body.phone = require_owner_phone(body.phone)
    if body.display_name is not None:
        user.display_name = body.display_name.strip() or user.display_name
        # keep existing email local part stable once assigned (avoid breaking identity)
    if body.phone is not None:
        user.phone = body.phone.strip() or user.phone
    db.commit()
    db.refresh(user)
    return {"ok": True}


@router.get("/workspace/contact")
def workspace_contact(user: User = Depends(get_current_user)):
    agent_email = f"{user.email_local_part}@mail.{settings.app_domain}" if user.email_local_part else None
    bot = settings.telegram_bot_username or "(set TELEGRAM_BOT_USERNAME)"
    return {
        "telegram_bot": f"@{bot}" if not bot.startswith("@") and bot != "(set TELEGRAM_BOT_USERNAME)" else bot,
        "telegram_linked": bool(user.telegram_chat_id),
        "telegram_username": user.telegram_username,
        "agent_email": agent_email,
    }


@router.post("/workspace/telegram-link-code")
def create_telegram_link_code(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    code = secrets.token_urlsafe(8)
    rec = TelegramLinkCode(user_id=user.id, code=code)
    db.add(rec)
    db.commit()
    bot = settings.telegram_bot_username
    hint = f"Send /start {code} to @{bot}" if bot else f"Send /start {code} to your bot"
    return {"ok": True, "code": code, "hint": hint}
