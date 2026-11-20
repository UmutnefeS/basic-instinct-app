"""Serve published sites to their owner only.

Gated by the app's own session cookie: no session or another user's session
gets 404, and drafts/discarded sites are never served. A site becomes
published only through the owner's Telegram confirm button.
"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from sqlalchemy.orm import Session
from ..auth import current_user
from ..db import get_db
from ..models import Site, User

router = APIRouter(tags=["sites"])


@router.get("/sites/{site_id}")
def serve_site(site_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    site = db.get(Site, site_id)
    if not site or site.user_id != user.id or site.status != "published":
        raise HTTPException(404, "not_found")
    return HTMLResponse(site.html)
