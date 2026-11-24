from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, JSONResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..db import get_db
from ..auth import get_current_user
from ..models import User, ConnectorAccount
from ..connectors import get_connector, CONNECTOR_REGISTRY

router = APIRouter(prefix="/connectors", tags=["connectors"])


class PatConnectBody(BaseModel):
    token: str
    meta: dict = {}


CONNECTOR_DESCRIPTIONS = {
    "google": "Gmail, Calendar, Tasks, Drive, Docs, Sheets, and Slides",
    "outlook": "Read, search, draft, send, and organize Outlook mail through Microsoft Graph",
    "linear": "Search and update Linear issues. Create issues and add comments",
    "notion": "Search, read, and manage Notion pages and databases",
    "github": "Read repositories, files, issues, pull requests, and code search. Create issues, pull requests, and comments",
    "slack": "Read and search Slack conversations and canvases. Send messages, reactions, reminders, and canvas updates",
    "granola": "Read your meeting notes, transcripts, and AI summaries",
}

CONNECTOR_ORDER = ["google", "outlook", "linear", "notion", "github", "slack", "granola"]


def _row(provider: str, account: ConnectorAccount | None):
    conn = get_connector(provider)
    missing = conn.missing_env() if conn else [f"UNIMPLEMENTED_{provider.upper()}"]
    return {
        "provider": provider,
        "name": {
            "google": "Google Workspace",
            "outlook": "Outlook",
            "linear": "Linear",
            "notion": "Notion",
            "github": "GitHub",
            "slack": "Slack",
            "granola": "Granola",
        }.get(provider, provider.title()),
        "subtitle": CONNECTOR_DESCRIPTIONS.get(provider, ""),
        "connected": bool(account and account.status == "connected"),
        "status": account.status if account else "disconnected",
        "missing_env": missing,
        "can_connect": True,  # always visible per spec
        "supports_oauth": getattr(conn, "supports_oauth", True) if conn else False,
    }


@router.get("")
def list_connectors(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = []
    accounts = {a.provider: a for a in db.execute(select(ConnectorAccount).where(ConnectorAccount.user_id == user.id)).scalars().all()}
    for p in CONNECTOR_ORDER:
        rows.append(_row(p, accounts.get(p)))
    return {"connectors": rows}


@router.get("/{provider}/start")
def connector_start(provider: str, request: Request, user: User = Depends(get_current_user)):
    if provider not in CONNECTOR_REGISTRY:
        raise HTTPException(status_code=404, detail="Unknown provider")
    conn = get_connector(provider)
    missing = conn.missing_env()
    if missing:
        return JSONResponse(status_code=501, content={"error": "missing_env", "missing": missing, "provider": provider})
    try:
        url = conn.start_auth_url(user.id)
        return {"ok": True, "auth_url": url}
    except NotImplementedError:
        # e.g. Granola PAT flow; UI can show modal, but route must exist
        return JSONResponse(status_code=501, content={"error": "oauth_not_available", "provider": provider, "message": "Use token connect"})


@router.get("/{provider}/callback")
def connector_callback(provider: str, request: Request, db: Session = Depends(get_db)):
    if provider not in CONNECTOR_REGISTRY:
        raise HTTPException(status_code=404, detail="Unknown provider")
    conn = get_connector(provider)
    missing = conn.missing_env()
    if missing:
        return JSONResponse(status_code=501, content={"error": "missing_env", "missing": missing, "provider": provider})
    try:
        result = conn.handle_callback(dict(request.query_params), db)
        # Redirect back to UI connectors page when possible
        from ..config import get_settings
        pub = get_settings().public_base_url.rstrip("/")
        return RedirectResponse(url=f"{pub}/connectors?connected={provider}")
    except Exception as e:
        from ..config import get_settings
        pub = get_settings().public_base_url.rstrip("/")
        return RedirectResponse(url=f"{pub}/connectors?error={provider}")


@router.post("/{provider}/connect-token")
def connector_connect_token(provider: str, body: PatConnectBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if provider not in CONNECTOR_REGISTRY:
        raise HTTPException(status_code=404, detail="Unknown provider")
    conn = get_connector(provider)
    # For PAT/API-key connectors (Granola may use this). Even if env missing for OAuth, token connect can work if provider supports it.
    try:
        account = conn.connect_with_token(user.id, body.token, body.meta or {}, db)
        return {"ok": True, "provider": provider, "status": account.status}
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/{provider}/disconnect")
def connector_disconnect(provider: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if provider not in CONNECTOR_REGISTRY:
        raise HTTPException(status_code=404, detail="Unknown provider")
    acct = db.execute(select(ConnectorAccount).where(ConnectorAccount.user_id == user.id, ConnectorAccount.provider == provider)).scalar_one_or_none()
    if acct:
        acct.status = "disconnected"
        acct.token_ciphertext = None
        acct.meta = {}
        db.commit()
    return {"ok": True}
