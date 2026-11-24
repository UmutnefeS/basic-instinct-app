from __future__ import annotations
from urllib.parse import urlencode
import httpx
from sqlalchemy.orm import Session
from .base import BaseConnector, _state, _parse_state, settings

AUTH_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"


class GitHubConnector(BaseConnector):
    provider = "github"
    supports_oauth = True
    required_env = ["GITHUB_CLIENT_ID", "GITHUB_CLIENT_SECRET"]

    def start_auth_url(self, user_id: str) -> str:
        params = {
            "client_id": settings.github_client_id,
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/github/callback",
            "scope": "read:user repo read:org",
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
        headers = {"Accept": "application/json"}
        data = {
            "client_id": settings.github_client_id,
            "client_secret": settings.github_client_secret,
            "code": code,
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/github/callback",
        }
        with httpx.Client(timeout=20, headers=headers) as client:
            r = client.post(TOKEN_URL, data=data)
            r.raise_for_status()
            token_data = r.json()
        self.upsert_tokens(db, user_id, token_data, meta={})
        return {"ok": True}

    def read(self, action: str, params: dict, db: Session, user_id: str):
        td = self.get_token_data(db, user_id) or {}
        token = td.get("access_token")
        if not token:
            raise RuntimeError("Not connected")
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        with httpx.Client(timeout=20, headers=headers) as client:
            if action == "github_search":
                q = params.get("q", "")
                kind = params.get("kind", "repositories")  # repositories, issues, code
                if kind == "issues":
                    r = client.get("https://api.github.com/search/issues", params={"q": q, "per_page": 10})
                elif kind == "code":
                    r = client.get("https://api.github.com/search/code", params={"q": q, "per_page": 10})
                else:
                    r = client.get("https://api.github.com/search/repositories", params={"q": q, "per_page": 10})
                r.raise_for_status()
                return r.json()
            if action == "github_get_file":
                repo = params.get("repo")  # owner/name
                path = params.get("path")
                ref = params.get("ref")
                if not repo or not path:
                    raise ValueError("repo and path required")
                p = {"ref": ref} if ref else None
                r = client.get(f"https://api.github.com/repos/{repo}/contents/{path}", params=p)
                r.raise_for_status()
                data = r.json()
                # don't decode large binaries; return metadata and content if text-ish and small
                return {"name": data.get("name"), "path": data.get("path"), "sha": data.get("sha"), "size": data.get("size"), "encoding": data.get("encoding"), "content": data.get("content"), "html_url": data.get("html_url")}
            raise NotImplementedError(action)
