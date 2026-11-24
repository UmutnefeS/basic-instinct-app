from __future__ import annotations
from urllib.parse import urlencode
import httpx
from sqlalchemy.orm import Session
from .base import BaseConnector, _state, _parse_state, settings

AUTH_URL = "https://linear.app/oauth/authorize"
TOKEN_URL = "https://api.linear.app/oauth/token"
API_URL = "https://api.linear.app/graphql"


class LinearConnector(BaseConnector):
    provider = "linear"
    supports_oauth = True
    required_env = ["LINEAR_CLIENT_ID", "LINEAR_CLIENT_SECRET"]

    def start_auth_url(self, user_id: str) -> str:
        params = {
            "client_id": settings.linear_client_id,
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/linear/callback",
            "response_type": "code",
            "scope": "read,write",
            "state": _state(user_id, self.provider),
            "prompt": "consent",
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
            "code": code,
            "redirect_uri": f"{settings.api_base_url.rstrip('/')}/connectors/linear/callback",
            "client_id": settings.linear_client_id,
            "client_secret": settings.linear_client_secret,
            "grant_type": "authorization_code",
        }
        with httpx.Client(timeout=20) as client:
            r = client.post(TOKEN_URL, data=data)
            r.raise_for_status()
            token_data = r.json()
        self.upsert_tokens(db, user_id, token_data, meta={})
        return {"ok": True}

    def _headers(self, db, user_id):
        td = self.get_token_data(db, user_id) or {}
        tok = td.get("access_token")
        return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}

    def _gql(self, db, user_id, query, variables=None):
        with httpx.Client(timeout=20) as client:
            r = client.post(API_URL, headers=self._headers(db, user_id), json={"query": query, "variables": variables or {}})
            r.raise_for_status()
            return r.json()

    def read(self, action: str, params: dict, db: Session, user_id: str):
        if action == "linear_search":
            q = params.get("q", "")
            query = """
            query($q: String!) { issueSearch(query: $q, first: 10) { nodes { id identifier title state { name } url } } }
            """ if q else """
            query { issues(first: 10) { nodes { id identifier title state { name } url } } }
            """
            data = self._gql(db, user_id, query, {"q": q} if q else None)
            if "issueSearch" in (data.get("data") or {}):
                return {"issues": data["data"]["issueSearch"]["nodes"]}
            return {"issues": ((data.get("data") or {}).get("issues") or {}).get("nodes", [])}
        if action == "linear_create_issue":
            title = params.get("title", "")
            team_id = params.get("team_id")
            desc = params.get("description", "")
            if not title or not team_id:
                raise ValueError("title and team_id required")
            mutation = """
            mutation($input: IssueCreateInput!) { issueCreate(input: $input) { success issue { id identifier title url } } }
            """
            variables = {"input": {"title": title, "teamId": team_id, "description": desc}}
            data = self._gql(db, user_id, mutation, variables)
            return data.get("data", {}).get("issueCreate", data)
        raise NotImplementedError(action)
