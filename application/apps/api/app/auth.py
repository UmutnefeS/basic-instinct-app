import secrets
from datetime import datetime, timedelta
from fastapi import Depends, HTTPException, Header, Request
from sqlalchemy.orm import Session
from sqlalchemy import select
from .db import get_db
from .models import User, Session as DbSession, LoginCode, Preference


SESSION_COOKIE = "bi_session"
SESSION_TTL_DAYS = 30


def get_session_token(request: Request, authorization: str | None = Header(default=None)) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        return cookie
    return None


def ensure_user_defaults(db: Session, user: User):
    if not user.preferences:
        pref = Preference(user_id=user.id, data={}, connections_paused=False)
        db.add(pref)
    if not user.email_local_part:
        user.email_local_part = allocate_mail_local_part(db, user.display_name or "user")
    db.commit()
    db.refresh(user)
    return user


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
    authorization: str | None = Header(default=None),
) -> User:
    token = get_session_token(request, authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Not authenticated")
    sess = db.execute(select(DbSession).where(DbSession.token == token)).scalar_one_or_none()
    if not sess:
        raise HTTPException(status_code=401, detail="Invalid session")
    if sess.expires_at and sess.expires_at < datetime.utcnow():
        db.delete(sess)
        db.commit()
        raise HTTPException(status_code=401, detail="Session expired")
    user = db.get(User, sess.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="User not found")
    require_owner_phone(user.phone)
    ensure_user_defaults(db, user)
    return user


def create_session(db: Session, user: User) -> DbSession:
    require_owner_phone(user.phone)
    token = secrets.token_urlsafe(48)
    sess = DbSession(
        user_id=user.id,
        token=token,
        expires_at=datetime.utcnow() + timedelta(days=SESSION_TTL_DAYS),
    )
    db.add(sess)
    db.commit()
    db.refresh(sess)
    return sess


ALLOWED_OWNER_PHONE = "+905432034702"

def require_owner_phone(value):
    digits = "".join(c for c in (value or "") if c.isascii() and c.isdigit())
    if len(digits) == 11 and digits.startswith("0"):
        digits = "90" + digits[1:]
    elif len(digits) == 10:
        digits = "90" + digits
    phone = "+" + digits
    if phone != ALLOWED_OWNER_PHONE:
        raise HTTPException(status_code=403, detail="Bu panel yalnız hesap sahibine açıktır.")
    return phone


def request_login_code(db: Session, phone: str, dev_login: bool = False) -> str:
    import hashlib, httpx
    from datetime import datetime, timedelta
    from .config import get_settings
    phone = require_owner_phone(phone)
    user = db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()
    if user is None or str(user.telegram_chat_id) != "5080185444":
        raise HTTPException(status_code=403, detail="Bağlı Telegram hesabı gerekli.")
    now = datetime.utcnow()
    latest = db.execute(select(LoginCode).where(LoginCode.phone == phone).order_by(LoginCode.id.desc()).limit(1)).scalar_one_or_none()
    if latest and latest.created_at > now - timedelta(seconds=60):
        raise HTTPException(status_code=429, detail="Yeni kod için 60 saniye bekleyin.")
    code = str(secrets.randbelow(90000000) + 10000000)
    digest = hashlib.sha256(code.encode()).hexdigest()[:11]
    for old in db.execute(select(LoginCode).where(LoginCode.phone == phone, LoginCode.consumed == False)).scalars():
        old.consumed = True
    lc = LoginCode(phone=phone, code="5" + digest, created_at=now)
    db.add(lc)
    token = get_settings().telegram_bot_token
    if not token:
        db.rollback()
        raise HTTPException(status_code=503, detail="Telegram kod gönderimi hazır değil.")
    try:
        with httpx.Client(timeout=20) as client:
            result = client.post(f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": user.telegram_chat_id, "text": f"CAT v2 panel giriş kodunuz: {code}\n5 dakika geçerlidir, tek kullanımlıktır. Kodu kimseyle paylaşmayın."})
            if result.status_code != 200 or not result.json().get("ok"):
                raise RuntimeError("delivery failed")
    except Exception:
        db.rollback()
        raise HTTPException(status_code=503, detail="Kod gönderilemedi. Daha sonra tekrar deneyin.") from None
    db.commit()
    return ""



def verify_login_code(db: Session, phone: str, code: str) -> User | None:
    import hashlib, hmac
    from datetime import datetime, timedelta
    phone = require_owner_phone(phone)
    lc = db.execute(select(LoginCode).where(LoginCode.phone == phone, LoginCode.consumed == False).order_by(LoginCode.id.desc()).limit(1).with_for_update()).scalar_one_or_none()
    if lc is None:
        return None
    if lc.created_at < datetime.utcnow() - timedelta(minutes=5) or len(lc.code) != 12 or not lc.code[0].isdigit() or int(lc.code[0]) < 1:
        lc.consumed = True
        db.commit()
        return None
    digest = hashlib.sha256(str(code).encode()).hexdigest()[:11]
    if len(str(code)) != 8 or not hmac.compare_digest(digest, lc.code[1:]):
        attempts = int(lc.code[0]) - 1
        lc.code = str(attempts) + lc.code[1:]
        if attempts == 0:
            lc.consumed = True
        db.commit()
        return None
    lc.consumed = True
    user = db.execute(select(User).where(User.phone == phone)).scalar_one_or_none()
    db.commit()
    return user



def slugify_local_part(name: str) -> str:
    import re

    base = name.strip().lower()
    base = re.sub(r"[^a-z0-9]+", "", base) or "user"
    return base[:32]


def allocate_mail_local_part(db: Session, display_name: str) -> str:
    base = slugify_local_part(display_name)
    candidate = base
    i = 2
    while db.execute(select(User).where(User.email_local_part == candidate)).scalar_one_or_none():
        candidate = f"{base}{i}"
        i += 1
        if i > 9999:
            candidate = f"{base}{secrets.token_hex(3)}"
            break
    return candidate
