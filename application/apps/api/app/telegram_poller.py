"""Long-polling Telegram bridge for Basic Instinct.

Outbound-only alternative to the webhook: polls Telegram getUpdates and feeds
each update into the same handler the webhook route uses. No inbound port or
public URL needed.
"""
import asyncio
import logging

import httpx

from .config import get_settings
from .db import SessionLocal
from .agent.root import handle_telegram_update

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
log = logging.getLogger("telegram_poller")

POLL_TIMEOUT = 30
_TASKS = set()  # updates run in the background so a long job never blocks polling


async def _handle(update: dict) -> None:
    msg = update.get("message") or update.get("edited_message") or {}
    chat = msg.get("chat") or {}
    sender = msg.get("from") or {}
    log.info("update_received update_id=%s kind=%s chat_id=%s sender_id=%s is_bot=%s targeted=%s", update.get("update_id"), "voice" if msg.get("voice") else "audio" if msg.get("audio") else "message" if msg else "other", chat.get("id"), sender.get("id"), sender.get("is_bot"), "@instinctbig_bot" in (msg.get("text") or "").casefold())
    db = SessionLocal()
    try:
        result = await handle_telegram_update(update, db)
        log.info("update_handled update_id=%s result=%s", update.get("update_id"), result.get("handled"))
    except Exception:
        log.exception("update %s failed", update.get("update_id"))
    finally:
        db.close()


async def main() -> None:
    settings = get_settings()
    token = settings.telegram_bot_token
    if not token:
        log.error("TELEGRAM_BOT_TOKEN is empty; poller exiting")
        return
    base = f"https://api.telegram.org/bot{token}"
    async with httpx.AsyncClient(timeout=POLL_TIMEOUT + 15) as client:
        try:
            await client.post(f"{base}/deleteWebhook", json={"drop_pending_updates": False})
            # fast-forward past any backlog so restarts do not replay old updates
            r = await client.get(f"{base}/getUpdates", params={"offset": -1, "timeout": 0})
            data = r.json()
            offset = None
            if data.get("ok") and data.get("result"):
                offset = data["result"][-1]["update_id"] + 1
        except Exception:
            log.exception("startup getUpdates failed")
            offset = None
        log.info("telegram poller started (offset=%s)", offset)
        while True:
            try:
                params = {"timeout": POLL_TIMEOUT}
                if offset is not None:
                    params["offset"] = offset
                r = await client.get(f"{base}/getUpdates", params=params)
                data = r.json()
                if not data.get("ok"):
                    log.warning("getUpdates not ok: %s", data.get("description"))
                    await asyncio.sleep(5)
                    continue
                for update in data.get("result", []):
                    offset = update["update_id"] + 1
                    task = asyncio.create_task(_handle(update))
                    _TASKS.add(task)
                    task.add_done_callback(_TASKS.discard)
            except Exception:
                log.exception("poll cycle failed")
                await asyncio.sleep(5)


if __name__ == "__main__":
    asyncio.run(main())
