from __future__ import annotations
import httpx
from sqlalchemy.orm import Session
from .base import BaseConnector, settings


class GranolaConnector(BaseConnector):
    provider = "granola"
    supports_oauth = False  # per spec: if no public OAuth, implement PAT/API-key connect modal
    required_env = ["GRANOLA_CLIENT_ID", "GRANOLA_CLIENT_SECRET"]  # reported if missing for OAuth start, but token connect path allowed

    def start_auth_url(self, user_id: str) -> str:
        # No standard public OAuth flow assumed; UI should use token connect.
        raise NotImplementedError("Use token connect")

    def handle_callback(self, params: dict, db: Session):
        raise NotImplementedError("No OAuth callback")

    def read(self, action: str, params: dict, db: Session, user_id: str):
        td = self.get_token_data(db, user_id) or {}
        token = td.get("access_token")
        if not token:
            raise RuntimeError("Not connected")
        # Attempt documented/common Granola API endpoint; if unavailable/fails, return response body/error as per spec
        base = (td.get("meta") or {}).get("base_url") or params.get("base_url") or "https://api.granola.ai"
        url = base.rstrip("/") + "/v1/notes"
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json"}
        try:
            with httpx.Client(timeout=20, headers=headers) as client:
                r = client.get(url, params={"limit": 20})
                # spec: "calls their documented API or fails with the response body"
                if r.status_code >= 300:
                    return {"ok": False, "status_code": r.status_code, "body": r.text}
                try:
                    data = r.json()
                except Exception:
                    data = {"body": r.text}
                return {"ok": True, "notes": data}
        except Exception as e:
            return {"ok": False, "error": str(e)}
