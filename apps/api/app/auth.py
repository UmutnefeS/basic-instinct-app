"""Session-cookie auth. Dev login + phone code stub (000000 without Twilio)."""
import re
import secrets
from fastapi import APIRouter, Depends, HTTPException, Response, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from .db import get_db
from .config import get_settings
from .models import User, Session as Sess

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "bi_session"


def _agent_local(db: Session, name: str) -> str:
    base = re.sub(r"[^a-z0-9]", "", (name or "user").lower()) or "user"
    candidate = base
    i = 2
    while db.query(User).filter(User.agent_local_part == candidate).first():
        candidate = f"{base}{i}"
        i += 1
    return candidate


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(COOKIE)
    if not token:
        raise HTTPException(401, "not_logged_in")
    sess = db.get(Sess, token)
    if not sess:
        raise HTTPException(401, "not_logged_in")
    user = db.get(User, sess.user_id)
    if not user:
        raise HTTPException(401, "not_logged_in")
    return user


def _set_session(response: Response, db: Session, user: User) -> str:
    nonce = secrets.token_urlsafe(24)
    sess = Sess(user_id=user.id, nonce=nonce)
    db.add(sess)
    db.commit()
    response.set_cookie(COOKIE, sess.token, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 30)
    return nonce


class DevLogin(BaseModel):
    name: str = ""
    phone: str = ""


@router.post("/dev")
def dev_login(body: DevLogin, response: Response, db: Session = Depends(get_db)):
    if not get_settings().dev_login:
        raise HTTPException(403, "dev_login_disabled")
    phone = body.phone.strip()
    user = db.query(User).filter(User.phone == phone).first() if phone else None
    if not user:
        user = User(display_name=body.name or "Friend", phone=phone)
        user.agent_local_part = _agent_local(db, user.display_name)
        db.add(user)
        db.commit()
    nonce = _set_session(response, db, user)
    return {"ok": True, "user_id": user.id, "nonce": nonce}


class RequestCode(BaseModel):
    phone: str


@router.post("/request-code")
def request_code(body: RequestCode):
    # No Twilio configured: development accepts 000000.
    return {"ok": True, "sent": True, "dev_code": "000000"}


class Verify(BaseModel):
    phone: str
    code: str
    name: str = ""


@router.post("/verify")
def verify(body: Verify, response: Response, db: Session = Depends(get_db)):
    if body.code != "000000":
        raise HTTPException(401, "invalid_code")
    user = db.query(User).filter(User.phone == body.phone).first()
    if not user:
        user = User(display_name=body.name or "Friend", phone=body.phone)
        user.agent_local_part = _agent_local(db, user.display_name)
        db.add(user)
        db.commit()
    nonce = _set_session(response, db, user)
    return {"ok": True, "user_id": user.id, "nonce": nonce}


@router.post("/logout")
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE)
    if token:
        sess = db.get(Sess, token)
        if sess:
            db.delete(sess)
            db.commit()
    response.delete_cookie(COOKIE)
    return {"ok": True}
