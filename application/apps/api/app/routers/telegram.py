from fastapi import APIRouter, Request, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..db import get_db
from ..config import get_settings
from ..models import User, TelegramLinkCode, AgentAction
from ..agent.root import handle_telegram_update, execute_confirmed_action

router = APIRouter(tags=["telegram"])
settings = get_settings()


@router.post("/telegram/webhook")
async def telegram_webhook(request: Request, db: Session = Depends(get_db)):
    # Optional secret token validation
    secret = settings.telegram_webhook_secret
    if secret:
        header = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if header != secret:
            raise HTTPException(status_code=403, detail="Invalid webhook secret")
    try:
        update = await request.json()
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid JSON")
    result = await handle_telegram_update(update, db)
    return {"ok": True, "result": result}


@router.post("/telegram/callback")
def telegram_callback_dev(payload: dict, db: Session = Depends(get_db)):
    # dev helper to simulate callback/action confirmation without Telegram
    return {"ok": False, "detail": "Use webhook or Telegram UI"}
