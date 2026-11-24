from __future__ import annotations
from urllib.parse import urlencode
import httpx
from sqlalchemy.orm import Session
from .base import BaseConnector, _state, _parse_state, settings

AUTH_URL = "https://api.notion.com/v1/oauth/authorize"
TOKEN_URL = "https://api.notion.com/v1/oauth/token"


class NotionConnector(BaseConnector):
    provider = "notion"
    supports_oauth = True
    required_env = ["NOTION_CLIENT_ID", "NOTION_CLIENT_SECRET"]

    def start_auth_url(self, user_id: str) -> str:
        params = {
            "client_id": settings.notion_client_id,
            "response_type": "code",
            "owner": "user",
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/notion/callback",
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
        # Notion uses basic auth for token exchange
        with httpx.Client(timeout=20) as client:
            r = client.post(
                TOKEN_URL,
                auth=(settings.notion_client_id, settings.notion_client_secret),
                json={"grant_type": "authorization_code", "code": code, "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/notion/callback"},
            )
            r.raise_for_status()
            token_data = r.json()
        self.upsert_tokens(db, user_id, token_data, meta={"workspace_id": token_data.get("workspace_id")})
        return {"ok": True}

    def read(self, action: str, params: dict, db: Session, user_id: str):
        td = self.get_token_data(db, user_id) or {}
        token = td.get("access_token")
        if not token:
            raise RuntimeError("Not connected")
        headers = {"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28", "Content-Type": "application/json"}
        with httpx.Client(timeout=20, headers=headers) as client:
            if action == "notion_search":
                q = params.get("q", "")
                r = client.post("https://api.notion.com/v1/search", json={"query": q, "page_size": 10})
                r.raise_for_status()
                results = r.json().get("results", [])
                out = []
                for it in results:
                    title = ""
                    if it.get("object") == "page":
                        props = it.get("properties", {})
                        for v in props.values():
                            if v.get("type") == "title":
                                arr = v.get("title", [])
                                title = "".join([x.get("plain_text", "") for x in arr])
                                break
                    elif it.get("object") == "database":
                        title = "".join([x.get("plain_text", "") for x in it.get("title", [])])
                    out.append({"id": it.get("id"), "object": it.get("object"), "title": title, "url": it.get("url")})
                return {"results": out}
            raise NotImplementedError(action)
