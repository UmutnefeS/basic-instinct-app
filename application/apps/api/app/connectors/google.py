from __future__ import annotations
import json
from urllib.parse import urlencode
from sqlalchemy.orm import Session
import httpx
from .base import BaseConnector, _state, _parse_state, settings

GOOGLE_SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/tasks.readonly",
]
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"


class GoogleConnector(BaseConnector):
    provider = "google"
    supports_oauth = True
    required_env = ["GOOGLE_CLIENT_ID", "GOOGLE_CLIENT_SECRET"]

    def start_auth_url(self, user_id: str) -> str:
        params = {
            "client_id": settings.google_client_id,
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/google/callback",
            "response_type": "code",
            "scope": " ".join(GOOGLE_SCOPES),
            "access_type": "offline",
            "prompt": "consent",
            "state": _state(user_id, self.provider),
        }
        return f"{AUTH_URL}?{urlencode(params)}"

    def handle_callback(self, params: dict, db: Session):
        code = params.get("code")
        state = params.get("state", "")
        if not code:
            raise ValueError("Missing code")
        st = _parse_state(state)
        user_id = st.get("u")
        if not user_id:
            raise ValueError("Invalid state")
        data = {
            "client_id": settings.google_client_id,
            "client_secret": settings.google_client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/google/callback",
        }
        with httpx.Client(timeout=20) as client:
            r = client.post(TOKEN_URL, data=data)
            r.raise_for_status()
            token_data = r.json()
        self.upsert_tokens(db, user_id, token_data, meta={"scopes": GOOGLE_SCOPES})
        return {"ok": True, "user_id": user_id}

    def _access_token(self, db: Session, user_id: str) -> str | None:
        td = self.get_token_data(db, user_id) or {}
        return td.get("access_token")

    def read(self, action: str, params: dict, db: Session, user_id: str):
        token = self._access_token(db, user_id)
        if not token:
            raise RuntimeError("Not connected")
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(timeout=20, headers=headers) as client:
            if action == "gmail_search":
                q = params.get("q", "")
                r = client.get("https://gmail.googleapis.com/gmail/v1/users/me/messages", params={"q": q, "maxResults": 10})
                r.raise_for_status()
                data = r.json()
                # fetch minimal metadata for each
                out = []
                for m in data.get("messages", [])[:10]:
                    mr = client.get(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{m['id']}", params={"format": "metadata", "metadataHeaders": ["Subject", "From", "Date"]})
                    if mr.status_code < 300:
                        jd = mr.json()
                        headers_list = jd.get("payload", {}).get("headers", [])
                        hmap = {h["name"]: h["value"] for h in headers_list}
                        out.append({"id": m["id"], "threadId": jd.get("threadId"), "snippet": jd.get("snippet"), "subject": hmap.get("Subject"), "from": hmap.get("From"), "date": hmap.get("Date")})
                return {"messages": out}
            if action == "gmail_get":
                msg_id = params.get("id")
                if not msg_id:
                    raise ValueError("id required")
                r = client.get(f"https://gmail.googleapis.com/gmail/v1/users/me/messages/{msg_id}", params={"format": "full"})
                r.raise_for_status()
                jd = r.json()
                headers_list = jd.get("payload", {}).get("headers", [])
                hmap = {h.get("name"): h.get("value") for h in headers_list}
                # best-effort plain text snippet/body extraction omitted deep parse; return safe fields
                return {"id": jd.get("id"), "threadId": jd.get("threadId"), "snippet": jd.get("snippet"), "headers": hmap}
            if action == "calendar_upcoming":
                import datetime as dt
                now = dt.datetime.utcnow().isoformat() + "Z"
                r = client.get("https://www.googleapis.com/calendar/v3/calendars/primary/events", params={"timeMin": now, "maxResults": 10, "singleEvents": True, "orderBy": "startTime"})
                r.raise_for_status()
                items = r.json().get("items", [])
                out = [{"id": i.get("id"), "summary": i.get("summary"), "start": i.get("start"), "end": i.get("end"), "htmlLink": i.get("htmlLink")} for i in items]
                return {"events": out}
            if action == "drive_search":
                q = params.get("q", "")
                query = f"name contains '{q.replace(chr(39), '')}'" if q else None
                pr = {"pageSize": 10, "fields": "files(id,name,mimeType,modifiedTime,webViewLink)"}
                if query:
                    pr["q"] = query
                r = client.get("https://www.googleapis.com/drive/v3/files", params=pr)
                r.raise_for_status()
                return {"files": r.json().get("files", [])}
            raise NotImplementedError(action)
