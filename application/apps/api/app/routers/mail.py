from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select, desc
from ..db import get_db
from ..auth import get_current_user
from ..models import User, MailMessage
from ..config import get_settings
import aiosmtplib
from email.message import EmailMessage
import httpx

router = APIRouter(tags=["mail"])
settings = get_settings()


class MailInjectBody(BaseModel):
    from_addr: str = "someone@example.com"
    to_local: str | None = None
    subject: str = "(no subject)"
    body_text: str = ""


class MailSendBody(BaseModel):
    to: str
    subject: str
    body_text: str
    confirm: bool = False


async def _send_via_resend(from_addr: str, to: str, subject: str, body_text: str):
    if not settings.resend_api_key:
        raise RuntimeError("RESEND_API_KEY missing")
    async with httpx.AsyncClient(timeout=20) as client:
        r = await client.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.resend_api_key}", "Content-Type": "application/json"},
            json={"from": from_addr, "to": [to], "subject": subject, "text": body_text},
        )
        if r.status_code >= 300:
            raise RuntimeError(f"Resend error {r.status_code}: {r.text[:200]}")
        return r.json()


async def _send_via_smtp(from_addr: str, to: str, subject: str, body_text: str):
    if not settings.smtp_url:
        raise RuntimeError("SMTP_URL missing")
    # smtp_url format: smtp://user:pass@host:port or smtps://...
    msg = EmailMessage()
    msg["From"] = from_addr
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body_text)
    # parse minimal
    from urllib.parse import urlparse
    u = urlparse(settings.smtp_url)
    host = u.hostname or "localhost"
    port = u.port or (465 if u.scheme == "smtps" else 587)
    username = u.username
    password = u.password
    use_tls = u.scheme == "smtps"
    start_tls = u.scheme == "smtp"
    await aiosmtplib.send(msg, hostname=host, port=port, username=username, password=password, use_tls=use_tls, start_tls=start_tls)
    return {"ok": True}


@router.post("/mail/inbound")
async def mail_inbound(request: Request, db: Session = Depends(get_db)):
    # Generic provider webhook handler: accept common JSON shapes (Resend/Cloudflare worker forward/custom)
    try:
        payload = await request.json()
    except Exception:
        form = await request.form()
        payload = dict(form)
    # Try to extract recipient local part
    to_addr = payload.get("to") or payload.get("recipient") or payload.get("envelope", {}).get("to") or ""
    if isinstance(to_addr, list):
        to_addr = to_addr[0] if to_addr else ""
    to_addr = str(to_addr)
    local = to_addr.split("@", 1)[0].strip().lower() if "@" in to_addr else ""
    user = None
    if local:
        user = db.execute(select(User).where(User.email_local_part == local)).scalar_one_or_none()
    if not user:
        # fallback: try to map by full address in to field "local@mail.domain"
        # if no mapping, store nothing user-visible; return 200 to avoid retries
        return {"ok": True, "stored": False, "reason": "unknown_recipient"}
    from_addr = payload.get("from") or payload.get("sender") or payload.get("from_addr") or ""
    if isinstance(from_addr, dict):
        from_addr = from_addr.get("email") or from_addr.get("address") or str(from_addr)
    subject = payload.get("subject") or "(no subject)"
    body_text = payload.get("text") or payload.get("body_text") or payload.get("body") or payload.get("stripped-text") or ""
    if isinstance(body_text, dict):
        body_text = body_text.get("text") or str(body_text)
    msg = MailMessage(
        user_id=user.id,
        direction="inbound",
        from_addr=str(from_addr),
        to_addr=to_addr,
        subject=str(subject),
        body_text=str(body_text),
        status="stored",
        raw_meta={"provider_payload_keys": list(payload.keys()) if isinstance(payload, dict) else []},
    )
    db.add(msg)
    db.commit()
    return {"ok": True, "stored": True, "user_id": user.id, "message_id": msg.id}


@router.post("/mail/dev/inject")
async def mail_dev_inject(body: MailInjectBody, db: Session = Depends(get_db)):
    to_local = (body.to_local or "").strip().lower()
    user = None
    if to_local:
        user = db.execute(select(User).where(User.email_local_part == to_local)).scalar_one_or_none()
    if not user:
        # pick first user for convenience in dev if ambiguous
        user = db.execute(select(User).order_by(User.created_at.asc())).scalars().first()
    if not user:
        raise HTTPException(status_code=404, detail="No user found")
    to_addr = f"{user.email_local_part}@mail.{settings.app_domain}"
    msg = MailMessage(
        user_id=user.id,
        direction="inbound",
        from_addr=body.from_addr,
        to_addr=to_addr,
        subject=body.subject,
        body_text=body.body_text,
        status="stored",
        raw_meta={"dev_inject": True},
    )
    db.add(msg)
    db.commit()
    return {"ok": True, "message_id": msg.id, "to": to_addr}


@router.get("/mail/inbox")
def mail_inbox(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    msgs = db.execute(select(MailMessage).where(MailMessage.user_id == user.id).order_by(desc(MailMessage.created_at)).limit(100)).scalars().all()
    return {
        "messages": [
            {
                "id": m.id,
                "direction": m.direction,
                "from_addr": m.from_addr,
                "to_addr": m.to_addr,
                "subject": m.subject,
                "body_text": m.body_text,
                "status": m.status,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in msgs
        ]
    }


@router.get("/mail/messages/{message_id}")
def mail_get_message(message_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    m = db.get(MailMessage, message_id)
    if not m or m.user_id != user.id:
        raise HTTPException(status_code=404, detail="Message not found")
    return {
        "id": m.id,
        "direction": m.direction,
        "from_addr": m.from_addr,
        "to_addr": m.to_addr,
        "subject": m.subject,
        "body_text": m.body_text,
        "status": m.status,
        "raw_meta": m.raw_meta or {},
        "created_at": m.created_at.isoformat() if m.created_at else None,
    }


@router.post("/mail/send")
async def mail_send(body: MailSendBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Agent tool path may call this with confirm=True after Telegram confirmation; UI/direct calls store or send
    from_addr = f"{user.email_local_part}@mail.{settings.app_domain}" if user.email_local_part else f"user@mail.{settings.app_domain}"
    status = "dry-run"
    meta = {}
    if not body.confirm:
        # require confirmation semantics upstream; but store as pending-like dry-run outbox record marker
        msg = MailMessage(
            user_id=user.id,
            direction="outbound",
            from_addr=from_addr,
            to_addr=body.to,
            subject=body.subject,
            body_text=body.body_text,
            status="pending_confirmation",
            raw_meta={"note": "confirmation required"},
        )
        db.add(msg)
        db.commit()
        return {"ok": True, "status": "pending_confirmation", "message_id": msg.id}

    try:
        if settings.resend_api_key:
            resp = await _send_via_resend(from_addr, body.to, body.subject, body.body_text)
            status = "sent"
            meta = {"provider": "resend", "response": resp}
        elif settings.smtp_url:
            resp = await _send_via_smtp(from_addr, body.to, body.subject, body.body_text)
            status = "sent"
            meta = {"provider": "smtp", "response": resp}
        else:
            status = "dry-run"
            meta = {"provider": "dry-run"}
    except Exception as e:
        status = "failed"
        meta = {"error": str(e)}
    msg = MailMessage(
        user_id=user.id,
        direction="outbound",
        from_addr=from_addr,
        to_addr=body.to,
        subject=body.subject,
        body_text=body.body_text,
        status=status,
        raw_meta=meta,
    )
    db.add(msg)
    db.commit()
    return {"ok": True, "status": status, "message_id": msg.id, "meta": meta}
