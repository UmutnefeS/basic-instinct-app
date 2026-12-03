"""Agent tools. Secrets never returned to the model — only labels/handles."""
import json
import secrets
import httpx
from urllib.parse import quote
from sqlalchemy.orm import Session
from ..models import VaultItem, Connector, Memory, MailMessage, Site
from ..connectors import google

# Generated images waiting to be attached to the Telegram reply. The free
# plan runs a single instance, so an in-process handoff is safe; the Telegram
# layer pops and sends them right after the agent answers.
PENDING_IMAGES = {}


def generate_image(db: Session, user_id: str, prompt: str = "") -> dict:
    """Free image generation (pollinations.ai, no key) handed to Telegram as a photo."""
    prompt = (prompt or "").strip()
    if not prompt:
        return {"error": "prompt required"}
    url = ('https://image.pollinations.ai/prompt/' + quote(prompt, safe='') +
           '?width=1024&height=1024&model=flux&seed=' + str(secrets.randbelow(100000000)) + '&nologo=true')
    try:
        with httpx.Client(timeout=90, follow_redirects=True) as client:
            r = client.get(url)
    except Exception as e:
        return {"error": "image generation failed: " + str(e)}
    ctype = r.headers.get("content-type", "")
    if r.status_code in (402, 429):
        return {'error': 'free image rate limit', 'user_message': 'Ücretsiz görsel hizmetinin kısa süreli limiti dolu. En az 45 saniye sonra tekrar deneyebilirsin. Görsel oluşturulmadı.'}
    if r.status_code != 200 or not ctype.startswith("image/") or len(r.content) < 5000:
        return {"error": "image service failed (HTTP " + str(r.status_code) + ")"}
    PENDING_IMAGES.setdefault(user_id, []).append((r.content, ctype.split(";")[0]))
    return {"ok": True, "note": "Image generated; it is attached to your reply as a Telegram photo automatically. "
            "Do not include any link, markdown image or data URI in your answer."}


def vault_list(db: Session, user_id: str) -> dict:
    items = db.query(VaultItem).filter(VaultItem.user_id == user_id).all()
    return {"items": [{"handle": f"vault:{i.id}", "kind": i.kind, "label": i.label, "meta": json.loads(i.meta or "{}")} for i in items]}


def gmail_search(db: Session, user_id: str, query: str = "") -> dict:
    return google.gmail_search(db, user_id, query)


def calendar_upcoming(db: Session, user_id: str) -> dict:
    return google.calendar_upcoming(db, user_id)


def drive_search(db: Session, user_id: str, query: str = "") -> dict:
    return google.drive_search(db, user_id, query)


def draft_reply(db: Session, user_id: str, text: str = "") -> dict:
    return {"draft": text, "sent": False}


def remember_preference(db: Session, user_id: str, key: str = "", value: str = "") -> dict:
    m = db.query(Memory).filter(Memory.user_id == user_id, Memory.key == key).first()
    if m:
        m.value = value
    else:
        m = Memory(user_id=user_id, key=key, value=value)
        db.add(m)
    db.commit()
    return {"ok": True, "key": key}


def mail_inbox(db: Session, user_id: str) -> dict:
    msgs = db.query(MailMessage).filter(MailMessage.user_id == user_id, MailMessage.direction == "in").order_by(MailMessage.created_at.desc()).limit(10).all()
    return {"messages": [{"id": m.id, "sender": m.sender, "subject": m.subject, "snippet": m.body[:200]} for m in msgs]}


def web_search(db: Session, user_id: str, query: str = "", limit: int = 4) -> dict:
    from . import web_free
    return web_free.search(query, limit)


def web_extract(db: Session, user_id: str, urls=None, url: str = "") -> dict:
    from . import web_free
    return web_free.extract(urls or url)


def hermes_task(db: Session, user_id: str, task: str = "") -> dict:
    from . import hermes_task as ht
    return ht.start(user_id, task)


def prepare_site(db: Session, user_id: str, title: str = "", html: str = "") -> dict:
    if not html or "<" not in html:
        return {"error": "html bos; tek dosyalik tam HTML uret (inline CSS/JS)"}
    site = Site(user_id=user_id, title=(title or "Site")[:200], html=html)
    db.add(site)
    db.commit()
    return {"site_id": site.id, "title": site.title, "status": "draft",
            "note": "Taslak kaydedildi; kullaniciya soyle: yayin ancak Telegram'daki Yayinla butonuyla olur."}


TOOL_SPECS = [
    {"type": "function", "function": {"name": "skill_list", "description": "List the built-in skill guides (Hermes skills adapted to Basic's own tools).", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "skill_load", "description": "Load one skill guide by name and follow it using the other tools.", "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}},
    {"type": "function", "function": {"name": "schedule_create", "description": "Create a persistent scheduled job (survives restarts, sends a Telegram message, no model call). kind=reminder needs text; kind=feed needs feeds (RSS urls) and optional keywords; kind=price needs url, regex (first group = price number) and max_price. schedule is Istanbul time: once:YYYY-MM-DDTHH:MM, daily:HH:MM, weekly:mon:HH:MM or every:30m / every:6h (minimum 30m). This is NOT Hermes cron.", "parameters": {"type": "object", "properties": {"kind": {"type": "string"}, "schedule": {"type": "string"}, "title": {"type": "string"}, "text": {"type": "string"}, "feeds": {"type": "array", "items": {"type": "string"}}, "keywords": {"type": "array", "items": {"type": "string"}}, "url": {"type": "string"}, "regex": {"type": "string"}, "max_price": {"type": "number"}}, "required": ["kind", "schedule"]}}},
    {"type": "function", "function": {"name": "schedule_list", "description": "List the user's scheduled jobs.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "schedule_delete", "description": "Delete a scheduled job by its id (first 4+ characters).", "parameters": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}}},
    {"type": "function", "function": {"name": "vault_list", "description": "List vault item labels, kinds and handles. Never returns secrets.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "gmail_search", "description": "Search the user's Gmail (read-only). Requires Google connected.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "calendar_upcoming", "description": "List upcoming calendar events.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "drive_search", "description": "Search Google Drive files by name.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "draft_reply", "description": "Draft a reply text. Does not send.", "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}},
    {"type": "function", "function": {"name": "remember_preference", "description": "Store a user preference key/value.", "parameters": {"type": "object", "properties": {"key": {"type": "string"}, "value": {"type": "string"}}, "required": ["key", "value"]}}},
    {"type": "function", "function": {"name": "mail_inbox", "description": "List recent inbound agent mail.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "prepare_site", "description": "Save a single-file HTML site draft. Publishing happens ONLY via the user's Telegram confirm button, never by you.", "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "html": {"type": "string"}}, "required": ["title", "html"]}}},
    {"type": "function", "function": {"name": "web_search", "description": "Search the public web (free, anonymous). ALWAYS use for changing facts like weather, exchange rates or news; include the place and date in the query. No account or key needed; returns an error instead of any paid fallback.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}}, "required": ["query"]}}},
    {"type": "function", "function": {"name": "web_extract", "description": "Read a public web page the user asked about (free, anonymous). Pass the URL(s). Only public http/https links without credentials.", "parameters": {"type": "object", "properties": {"urls": {"type": "array", "items": {"type": "string"}}, "url": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "hermes_task", "description": "Hand a heavy job (build a web page/app, run a multi-step automation) to the Hermes agent on the user's phone. Runs in the background; the result arrives later as a separate Telegram message. Use only when the user asks for such a build; for small pages use prepare_site.", "parameters": {"type": "object", "properties": {"task": {"type": "string"}}, "required": ["task"]}}},
    {"type": "function", "function": {"name": "generate_image", "description": "Generate an image from a text prompt. The image is sent to the user as a Telegram photo automatically; answer with plain text only.", "parameters": {"type": "object", "properties": {"prompt": {"type": "string"}}, "required": ["prompt"]}}},
]

from .scheduler import schedule_create, schedule_list, schedule_delete
from .skills import skill_list, skill_load

DISPATCH = {
    "skill_list": skill_list,
    "skill_load": skill_load,
    "schedule_create": schedule_create,
    "schedule_list": schedule_list,
    "schedule_delete": schedule_delete,
    "vault_list": vault_list,
    "gmail_search": gmail_search,
    "calendar_upcoming": calendar_upcoming,
    "drive_search": drive_search,
    "draft_reply": draft_reply,
    "remember_preference": remember_preference,
    "mail_inbox": mail_inbox,
    "prepare_site": prepare_site,
    "web_search": web_search,
    "web_extract": web_extract,
    "generate_image": generate_image,
    "hermes_task": hermes_task,
}
