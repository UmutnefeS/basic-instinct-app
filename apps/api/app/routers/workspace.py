from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..config import get_settings
from ..auth import current_user
from ..models import User

router = APIRouter(tags=["workspace"])


@router.get("/workspace/contact")
def contact(user: User = Depends(current_user)):
    s = get_settings()
    bot = s.telegram_bot_username
    email = f"{user.agent_local_part}@mail.{s.app_domain}" if user.agent_local_part else ""
    return {
        "telegram_bot": f"@{bot}" if bot else "",
        "telegram_deep_link": f"https://t.me/{bot}" if bot else "",
        "agent_email": email or "not provisioned",
    }


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {
        "id": user.id,
        "display_name": user.display_name,
        "phone": user.phone,
        "telegram_username": user.telegram_username,
        "telegram_linked": bool(user.telegram_user_id),
        "agent_local_part": user.agent_local_part,
    }


class MePatch(BaseModel):
    display_name: str | None = None
    telegram_username: str | None = None


@router.patch("/me")
def patch_me(body: MePatch, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.display_name is not None:
        user.display_name = body.display_name
    if body.telegram_username is not None:
        user.telegram_username = body.telegram_username
    db.commit()
    return {"ok": True}
