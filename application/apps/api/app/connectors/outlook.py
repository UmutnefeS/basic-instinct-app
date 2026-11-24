from __future__ import annotations
from urllib.parse import urlencode
import httpx
from sqlalchemy.orm import Session
from .base import BaseConnector, _state, _parse_state, settings

AUTH_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/authorize"
TOKEN_URL = "https://login.microsoftonline.com/common/oauth2/v2.0/token"
SCOPES = ["offline_access", "User.Read", "Mail.Read", "Calendars.Read"]


class OutlookConnector(BaseConnector):
    provider = "outlook"
    supports_oauth = True
    required_env = ["MICROSOFT_CLIENT_ID", "MICROSOFT_CLIENT_SECRET"]

    def start_auth_url(self, user_id: str) -> str:
        params = {
            "client_id": settings.microsoft_client_id,
            "response_type": "code",
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/outlook/callback",
            "response_mode": "query",
            "scope": " ".join(SCOPES),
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
            "client_id": settings.microsoft_client_id,
            "client_secret": settings.microsoft_client_secret,
            "code": code,
            "grant_type": "authorization_code",
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/outlook/callback",
            "scope": " ".join(SCOPES),
        }
        with httpx.Client(timeout=20) as client:
            r = client.post(TOKEN_URL, data=data)
            r.raise_for_status()
            token_data = r.json()
        self.upsert_tokens(db, user_id, token_data, meta={"scopes": SCOPES})
        return {"ok": True}

    def _token(self, db: Session, user_id: str):
        td = self.get_token_data(db, user_id) or {}
        return td.get("access_token")

    def read(self, action: str, params: dict, db: Session, user_id: str):
        token = self._token(db, user_id)
        if not token:
            raise RuntimeError("Not connected")
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(timeout=20, headers=headers) as client:
            if action == "outlook_search":
                q = params.get("q", "")
                # Microsoft Graph search endpoint varies; use messages?$search for simplicity
                h = dict(headers)
                h["ConsistencyLevel"] = "eventual"
                r = client.get("https://graph.microsoft.com/v1.0/me/messages", headers=h, params={"$search": f'"{q}"', "$top": 10} if q else {"$top": 10})
                r.raise_for_status()
                items = r.json().get("value", [])
                out = [{"id": i.get("id"), "subject": i.get("subject"), "from": (i.get("from") or {}).get("emailAddress"), "receivedDateTime": i.get("receivedDateTime"), "bodyPreview": i.get("bodyPreview")} for i in items]
                return {"messages": out}
            raise NotImplementedError(action)
