from __future__ import annotations
from urllib.parse import urlencode
import httpx
from sqlalchemy.orm import Session
from .base import BaseConnector, _state, _parse_state, settings

AUTH_URL = "https://slack.com/oauth/v2/authorize"
TOKEN_URL = "https://slack.com/api/oauth.v2.access"
# read scopes (user-level where applicable for search/conversations)
SCOPES = "search:read,channels:history,channels:read,groups:history,groups:read,im:history,im:read,mpim:history,mpim:read,users:read,chat:write,reactions:write,reminders:write"


class SlackConnector(BaseConnector):
    provider = "slack"
    supports_oauth = True
    required_env = ["SLACK_CLIENT_ID", "SLACK_CLIENT_SECRET"]

    def start_auth_url(self, user_id: str) -> str:
        params = {
            "client_id": settings.slack_client_id,
            "scope": "",  # bot scopes if needed; use user_scope for search/read
            "user_scope": SCOPES,
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/slack/callback",
            "state": _state(user_id, self.provider),
        }
        return f"{AUTH_URL}?{urlencode(params)}"

    def handle_callback(self, params: dict, db: Session):
        code = params.get("code")
        state = params.get("state", "")
        st = _parse_state(state)
        user_id = st.get("u")
        if not code or not user_id:
            raise ValueError("Invalid callback")
        data = {
            "client_id": settings.slack_client_id,
            "client_secret": settings.slack_client_secret,
            "code": code,
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/slack/callback",
        }
        with httpx.Client(timeout=20) as client:
            r = client.post(TOKEN_URL, data=data)
            r.raise_for_status()
            token_data = r.json()
        self.upsert_tokens(db, user_id, token_data, meta={"team": token_data.get("team")})
        return {"ok": True}

    def _user_token(self, db, user_id):
        td = self.get_token_data(db, user_id) or {}
        authed = td.get("authed_user") or {}
        return authed.get("access_token") or td.get("access_token")

    def read(self, action: str, params: dict, db: Session, user_id: str):
        token = self._user_token(db, user_id)
        if not token:
            raise RuntimeError("Not connected")
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(timeout=20, headers=headers) as client:
            if action == "slack_search":
                q = params.get("q", "")
                r = client.get("https://slack.com/api/search.messages", params={"query": q, "count": 10})
                r.raise_for_status()
                return r.json()
            if action == "slack_post":
                # write action; called only after confirmation by agent flow but implemented here
                channel = params.get("channel")
                text = params.get("text", "")
                if not channel:
                    raise ValueError("channel required")
                r = client.post("https://slack.com/api/chat.postMessage", json={"channel": channel, "text": text})
                r.raise_for_status()
                return r.json()
            raise NotImplementedError(action)
