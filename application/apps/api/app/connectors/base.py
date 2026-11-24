from __future__ import annotations
from dataclasses import dataclass
from typing import Any, Optional
from urllib.parse import urlencode
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..config import get_settings
from ..models import ConnectorAccount
from ..crypto import encrypt_text, decrypt_text
import json
import base64
import secrets
import time

settings = get_settings()


class MissingEnvError(Exception):
    pass


class BaseConnector:
    provider: str = "base"
    supports_oauth: bool = True
    required_env: list[str] = []

    def missing_env(self) -> list[str]:
        missing = []
        for name in self.required_env:
            val = getattr(settings, name.lower(), None)
            if val is None or str(val).strip() == "":
                missing.append(name)
        return missing

    def start_auth_url(self, user_id: str) -> str:
        raise NotImplementedError

    def handle_callback(self, params: dict, db: Session):
        raise NotImplementedError

    def connect_with_token(self, user_id: str, token: str, meta: dict, db: Session):
        acct = db.execute(select(ConnectorAccount).where(ConnectorAccount.user_id == user_id, ConnectorAccount.provider == self.provider)).scalar_one_or_none()
        if not acct:
            acct = ConnectorAccount(user_id=user_id, provider=self.provider)
            db.add(acct)
        acct.status = "connected"
        acct.token_ciphertext = encrypt_text(json.dumps({"access_token": token, "type": "pat", "meta": meta}))
        acct.meta = meta or {}
        db.commit()
        db.refresh(acct)
        return acct

    def get_account(self, db: Session, user_id: str) -> ConnectorAccount | None:
        return db.execute(select(ConnectorAccount).where(ConnectorAccount.user_id == user_id, ConnectorAccount.provider == self.provider)).scalar_one_or_none()

    def get_token_data(self, db: Session, user_id: str) -> dict | None:
        acct = self.get_account(db, user_id)
        if not acct or not acct.token_ciphertext:
            return None
        raw = decrypt_text(acct.token_ciphertext)
        try:
            return json.loads(raw)
        except Exception:
            return {"access_token": raw}

    def upsert_tokens(self, db: Session, user_id: str, token_data: dict, meta: dict | None = None):
        acct = self.get_account(db, user_id)
        if not acct:
            acct = ConnectorAccount(user_id=user_id, provider=self.provider)
            db.add(acct)
        acct.status = "connected"
        acct.token_ciphertext = encrypt_text(json.dumps(token_data))
        if meta is not None:
            acct.meta = meta
        db.commit()
        db.refresh(acct)
        return acct

    # Tool/read operations - default 501-like behavior signaled to caller
    def read(self, action: str, params: dict, db: Session, user_id: str):
        raise NotImplementedError(f"{self.provider}:{action} not implemented")


def _state(user_id: str, provider: str) -> str:
    payload = {"u": user_id, "p": provider, "t": int(time.time()), "n": secrets.token_hex(8)}
    return base64.urlsafe_b64encode(json.dumps(payload).encode()).decode()


def _parse_state(state: str) -> dict:
    try:
        data = json.loads(base64.urlsafe_b64decode(state.encode()).decode())
        return data
    except Exception:
        return {}


# Import concrete connectors
from .google import GoogleConnector
from .outlook import OutlookConnector
from .linear import LinearConnector
from .notion import NotionConnector
from .github import GitHubConnector
from .slack import SlackConnector
from .granola import GranolaConnector

CONNECTOR_REGISTRY: dict[str, BaseConnector] = {
    "google": GoogleConnector(),
    "outlook": OutlookConnector(),
    "linear": LinearConnector(),
    "notion": NotionConnector(),
    "github": GitHubConnector(),
    "slack": SlackConnector(),
    "granola": GranolaConnector(),
}


def get_connector(provider: str) -> BaseConnector | None:
    return CONNECTOR_REGISTRY.get(provider)
