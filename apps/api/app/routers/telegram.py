"""Telegram webhook: allowlist, /start binding, root agent reply."""
import httpx
from fastapi import APIRouter, Request, HTTPException
from sqlalchemy.orm import Session
from ..db import SessionLocal
from ..config import get_settings
from ..models import User, Session as Sess
from ..agent import root

router = APIRouter(prefix="/telegram", tags=["telegram"])
API = "https://api.telegram.org"


def _send(token: str, chat_id, text: str):
    if not token:
        return
    with httpx.Client(timeout=30) as client:
        client.post(f"{API}/bot{token}/sendMessage", json={"chat_id": chat_id, "text": text[:4000]})


@router.post("/webhook")
async def webhook(request: Request):
    s = get_settings()
    if s.telegram_webhook_secret:
        got = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if got != s.telegram_webhook_secret:
            raise HTTPException(403, "bad_secret")
    update = await request.json()
    message = update.get("message") or update.get("edited_message")
    if not message:
        return {"ok": True}
    chat_id = message["chat"]["id"]
    from_user = message.get("from", {})
    tg_id = str(from_user.get("id", ""))
    text = message.get("text", "")

    if s.telegram_allowlist and tg_id not in s.telegram_allowlist:
        return {"ok": True}  # drop silently

    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_user_id == tg_id).first()
        if text.startswith("/start"):
            payload = text.split(" ", 1)[1].strip() if " " in text else ""
            sess = db.query(Sess).filter(Sess.nonce == payload).first() if payload else None
            if sess:
                u = db.get(User, sess.user_id)
                if u:
                    u.telegram_user_id = tg_id
                    u.telegram_username = from_user.get("username", "")
                    db.commit()
                    _send(s.telegram_bot_token, chat_id, f"Linked to {u.display_name}'s workspace. You can talk to me now.")
                    return {"ok": True}
            _send(s.telegram_bot_token, chat_id, f"Welcome to Basic Instinct. Log in at {s.public_base_url}/login then link Telegram from Preferences.")
            return {"ok": True}
        if not user:
            _send(s.telegram_bot_token, chat_id, f"I don't know you yet. Log in at {s.public_base_url}/login and link Telegram from Preferences.")
            return {"ok": True}
        reply = root.run(db, user, text)
        _send(s.telegram_bot_token, chat_id, reply)
        return {"ok": True}
    finally:
        db.close()
