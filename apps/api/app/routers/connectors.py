from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session
from ..db import get_db
from ..auth import current_user
from ..config import get_settings
from ..models import User, Connector
from ..connectors import google

router = APIRouter(prefix="/connectors", tags=["connectors"])

CATALOG = [
    {"provider": "google", "name": "Google Workspace", "subtitle": "Gmail, Calendar, Tasks, Drive, Docs, Sheets, and Slides", "live": True},
    {"provider": "outlook", "name": "Outlook", "subtitle": "Read, search, draft, send, and organize Outlook mail through Microsoft Graph", "live": False},
    {"provider": "linear", "name": "Linear", "subtitle": "Search and update Linear issues. Create issues and add comments", "live": False},
    {"provider": "notion", "name": "Notion", "subtitle": "Search, read, and manage Notion pages and databases", "live": False},
    {"provider": "github", "name": "GitHub", "subtitle": "Read repositories, files, issues, pull requests, and code search. Create issues, pull requests, and comments", "live": False},
    {"provider": "slack", "name": "Slack", "subtitle": "Read and search Slack conversations and canvases. Send messages, reactions, reminders, and canvas updates", "live": False},
    {"provider": "granola", "name": "Granola", "subtitle": "Read your meeting notes, transcripts, and AI summaries", "live": False},
]


@router.get("")
def list_connectors(user: User = Depends(current_user), db: Session = Depends(get_db)):
    conns = {c.provider: c for c in db.query(Connector).filter(Connector.user_id == user.id).all()}
    rows = []
    for item in CATALOG:
        c = conns.get(item["provider"])
        rows.append({**item, "connected": bool(c), "account_email": c.account_email if c else "", "id": c.id if c else ""})
    return {"connectors": rows}


@router.post("/google/start")
def google_start(user: User = Depends(current_user), db: Session = Depends(get_db)):
    res = google.start(db, user.id)
    if res.get("status") == 501:
        raise HTTPException(501, res["error"])
    return res


@router.get("/google/callback")
def google_callback(code: str = "", state: str = "", user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not code:
        raise HTTPException(400, "missing_code")
    res = google.callback(db, user.id, code)
    if res.get("status") == 501:
        raise HTTPException(501, res["error"])
    return RedirectResponse(url="/connectors")


@router.post("/{conn_id}/disconnect")
def disconnect(conn_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Connector, conn_id)
    if not c or c.user_id != user.id:
        raise HTTPException(404, "not_found")
    db.delete(c)
    db.commit()
    return {"ok": True}
