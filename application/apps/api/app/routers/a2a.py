from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select, or_, and_
from ..db import get_db
from ..models import User, TrustedLink, Preference
from ..config import get_settings
import httpx

router = APIRouter(tags=["a2a"])
settings = get_settings()


class A2ASendBody(BaseModel):
    from_user_id: str
    to_user_id: str
    text: str


@router.post("/a2a/in")
async def a2a_in(body: A2ASendBody, db: Session = Depends(get_db)):
    # internal endpoint used by agent tool / server-side routing
    sender = db.get(User, body.from_user_id)
    target = db.get(User, body.to_user_id)
    if not sender or not target:
        raise HTTPException(status_code=404, detail="User not found")
    # verify trusted + active and not paused
    link = db.execute(select(TrustedLink).where(
        or_(
            and_(TrustedLink.from_user_id == sender.id, TrustedLink.to_user_id == target.id),
            and_(TrustedLink.from_user_id == target.id, TrustedLink.to_user_id == sender.id),
        )
    )).scalar_one_or_none()
    if not link or link.status != "active":
        raise HTTPException(status_code=403, detail="No active trusted link")
    sender_pref = db.execute(select(Preference).where(Preference.user_id == sender.id)).scalar_one_or_none()
    target_pref = db.execute(select(Preference).where(Preference.user_id == target.id)).scalar_one_or_none()
    if (sender_pref and sender_pref.connections_paused) or (target_pref and target_pref.connections_paused):
        raise HTTPException(status_code=403, detail="Connections paused")

    if not target.telegram_chat_id:
        raise HTTPException(status_code=400, detail="Target has no Telegram chat linked")
    if not settings.telegram_bot_token:
        raise HTTPException(status_code=501, detail="TELEGRAM_BOT_TOKEN missing")

    msg_text = f"From {sender.display_name}'s agent:\n{body.text}"
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",
            json={"chat_id": target.telegram_chat_id, "text": msg_text},
        )
        if r.status_code >= 300:
            raise HTTPException(status_code=502, detail=f"Telegram send failed: {r.text[:200]}")
    return {"ok": True, "delivered": True}
