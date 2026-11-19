"""Google Workspace OAuth (read-only scopes). Tokens stored encrypted."""
import json
import secrets
import httpx
from urllib.parse import urlencode
from sqlalchemy.orm import Session
from ..config import get_settings
from ..models import Connector
from ..crypto import encrypt, decrypt

SCOPES = [
    "openid", "email", "profile",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/tasks.readonly",
]
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


def start(db: Session, user_id: str) -> dict:
    s = get_settings()
    if not s.google_client_id:
        return {"error": "Set GOOGLE_CLIENT_ID", "status": 501}
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": s.google_client_id,
        "redirect_uri": s.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
    }
    return {"auth_url": f"{AUTH_URL}?{urlencode(params)}", "state": state}


def callback(db: Session, user_id: str, code: str) -> dict:
    s = get_settings()
    if not s.google_client_id:
        return {"error": "Set GOOGLE_CLIENT_ID", "status": 501}
    with httpx.Client(timeout=30) as client:
        r = client.post(TOKEN_URL, data={
            "client_id": s.google_client_id,
            "client_secret": s.google_client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": s.google_redirect_uri,
        })
        tok = r.json()
        email = ""
        if "access_token" in tok:
            ui = client.get("https://www.googleapis.com/oauth2/v2/userinfo",
                            headers={"Authorization": f"Bearer {tok['access_token']}"})
            email = ui.json().get("email", "")
    existing = db.query(Connector).filter(Connector.user_id == user_id, Connector.provider == "google").first()
    if existing:
        db.delete(existing)
        db.commit()
    conn = Connector(user_id=user_id, provider="google", account_email=email,
                     token_enc=encrypt(json.dumps(tok)), scopes=" ".join(SCOPES))
    db.add(conn)
    db.commit()
    return {"ok": True, "email": email}


def _access_token(db: Session, user_id: str) -> str:
    conn = db.query(Connector).filter(Connector.user_id == user_id, Connector.provider == "google").first()
    if not conn:
        return ""
    tok = json.loads(decrypt(conn.token_enc) or "{}")
    s = get_settings()
    if tok.get("refresh_token") and s.google_client_id:
        with httpx.Client(timeout=30) as client:
            r = client.post(TOKEN_URL, data={
                "client_id": s.google_client_id,
                "client_secret": s.google_client_secret,
                "refresh_token": tok["refresh_token"],
                "grant_type": "refresh_token",
            })
            new = r.json()
            if "access_token" in new:
                tok["access_token"] = new["access_token"]
                conn.token_enc = encrypt(json.dumps(tok))
                db.commit()
    return tok.get("access_token", "")


def gmail_search(db: Session, user_id: str, query: str = "") -> dict:
    token = _access_token(db, user_id)
    if not token:
        return {"error": "Google not connected. Add your account in Connectors."}
    with httpx.Client(timeout=30) as client:
        r = client.get("https://gmail.googleapis.com/gmail/v1/users/me/messages",
                       params={"q": query, "maxResults": 5},
                       headers={"Authorization": f"Bearer {token}"})
        data = r.json()
        out = []
        for m in data.get("messages", [])[:5]:
            d = client.get(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}",
                           params={"format": "metadata", "metadataHeaders": ["Subject", "From"]},
                           headers={"Authorization": f"Bearer {token}"}).json()
            headers = {h["name"]: h["value"] for h in d.get("payload", {}).get("headers", [])}
            out.append({"id": m["id"], "subject": headers.get("Subject", ""), "from": headers.get("From", ""), "snippet": d.get("snippet", "")})
        return {"results": out}


def calendar_upcoming(db: Session, user_id: str) -> dict:
    token = _access_token(db, user_id)
    if not token:
        return {"error": "Google not connected."}
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).isoformat()
    with httpx.Client(timeout=30) as client:
        r = client.get("https://www.googleapis.com/calendar/v3/calendars/primary/events",
                       params={"timeMin": now, "maxResults": 5, "singleEvents": True, "orderBy": "startTime"},
                       headers={"Authorization": f"Bearer {token}"})
        data = r.json()
        return {"events": [{"summary": e.get("summary", ""), "start": e.get("start", {}).get("dateTime", e.get("start", {}).get("date", ""))} for e in data.get("items", [])]}


def drive_search(db: Session, user_id: str, query: str = "") -> dict:
    token = _access_token(db, user_id)
    if not token:
        return {"error": "Google not connected."}
    q = f"name contains '{query}'" if query else ""
    with httpx.Client(timeout=30) as client:
        r = client.get("https://www.googleapis.com/drive/v3/files",
                       params={"q": q, "pageSize": 5, "fields": "files(id,name,mimeType)"},
                       headers={"Authorization": f"Bearer {token}"})
        return {"files": r.json().get("files", [])}
