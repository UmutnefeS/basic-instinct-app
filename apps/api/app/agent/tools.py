"""Agent tools. Secrets never returned to the model — only labels/handles."""
import json
from sqlalchemy.orm import Session
from ..models import VaultItem, Connector, Memory, MailMessage, Site
from ..connectors import google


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


def prepare_site(db: Session, user_id: str, title: str = "", html: str = "") -> dict:
    if not html or "<" not in html:
        return {"error": "html bos; tek dosyalik tam HTML uret (inline CSS/JS)"}
    site = Site(user_id=user_id, title=(title or "Site")[:200], html=html)
    db.add(site)
    db.commit()
    return {"site_id": site.id, "title": site.title, "status": "draft",
            "note": "Taslak kaydedildi; kullaniciya soyle: yayin ancak Telegram'daki Yayinla butonuyla olur."}


TOOL_SPECS = [
    {"type": "function", "function": {"name": "vault_list", "description": "List vault item labels, kinds and handles. Never returns secrets.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "gmail_search", "description": "Search the user's Gmail (read-only). Requires Google connected.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "calendar_upcoming", "description": "List upcoming calendar events.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "drive_search", "description": "Search Google Drive files by name.", "parameters": {"type": "object", "properties": {"query": {"type": "string"}}}}},
    {"type": "function", "function": {"name": "draft_reply", "description": "Draft a reply text. Does not send.", "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}},
    {"type": "function", "function": {"name": "remember_preference", "description": "Store a user preference key/value.", "parameters": {"type": "object", "properties": {"key": {"type": "string"}, "value": {"type": "string"}}, "required": ["key", "value"]}}},
    {"type": "function", "function": {"name": "mail_inbox", "description": "List recent inbound agent mail.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "prepare_site", "description": "Save a single-file HTML site draft. Publishing happens ONLY via the user's Telegram confirm button, never by you.", "parameters": {"type": "object", "properties": {"title": {"type": "string"}, "html": {"type": "string"}}, "required": ["title", "html"]}}},
]

DISPATCH = {
    "vault_list": vault_list,
    "gmail_search": gmail_search,
    "calendar_upcoming": calendar_upcoming,
    "drive_search": drive_search,
    "draft_reply": draft_reply,
    "remember_preference": remember_preference,
    "mail_inbox": mail_inbox,
    "prepare_site": prepare_site,
}
