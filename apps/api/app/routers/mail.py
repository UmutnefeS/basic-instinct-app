"""Mail identity + inbound + dev inject + outbox (dry-run without provider)."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..auth import current_user
from ..config import get_settings
from ..models import User, MailMessage

router = APIRouter(prefix="/mail", tags=["mail"])


class Inject(BaseModel):
    sender: str = "someone@example.com"
    subject: str = ""
    body: str = ""


@router.post("/dev/inject")
def inject(body: Inject, user: User = Depends(current_user), db: Session = Depends(get_db)):
    msg = MailMessage(user_id=user.id, direction="in", sender=body.sender,
                      recipient=f"{user.agent_local_part}@mail.{get_settings().app_domain}",
                      subject=body.subject, body=body.body, status="stored")
    db.add(msg)
    db.commit()
    return {"id": msg.id}


@router.post("/inbound")
def inbound(payload: dict, db: Session = Depends(get_db)):
    # Provider webhook (Cloudflare Worker / Resend). Match recipient local part to a user.
    recipient = payload.get("to", "") or payload.get("recipient", "")
    local = recipient.split("@")[0]
    user = db.query(User).filter(User.agent_local_part == local).first()
    if not user:
        raise HTTPException(404, "unknown_recipient")
    msg = MailMessage(user_id=user.id, direction="in", sender=payload.get("from", ""),
                      recipient=recipient, subject=payload.get("subject", ""),
                      body=payload.get("text", "") or payload.get("body", ""), status="stored")
    db.add(msg)
    db.commit()
    return {"ok": True, "id": msg.id}


@router.get("/inbox")
def inbox(user: User = Depends(current_user), db: Session = Depends(get_db)):
    msgs = db.query(MailMessage).filter(MailMessage.user_id == user.id, MailMessage.direction == "in").order_by(MailMessage.created_at.desc()).all()
    return {"messages": [{"id": m.id, "sender": m.sender, "subject": m.subject, "body": m.body, "created_at": m.created_at.isoformat()} for m in msgs]}
