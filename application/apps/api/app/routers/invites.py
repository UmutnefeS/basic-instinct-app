from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import select
import re
from ..db import get_db
from ..auth import get_current_user
from ..models import User, Invite
from ..config import get_settings

router = APIRouter(tags=["invites"])
settings = get_settings()

SLUG_RE = re.compile(r"^[a-z0-9-]{8,64}$")


class InviteCreate(BaseModel):
    slug: str = Field(..., min_length=8, max_length=64)
    cap: int = Field(default=1, ge=1, le=1000)


@router.get("/invites")
def list_invites(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    invites = db.execute(select(Invite).where(Invite.owner_user_id == user.id).order_by(Invite.created_at.desc())).scalars().all()
    out = []
    for inv in invites:
        url = f"{settings.public_base_url.rstrip('/')}/join/{inv.slug}"
        out.append({
            "id": inv.id,
            "slug": inv.slug,
            "cap": inv.cap,
            "used": inv.used,
            "url": url,
            "created_at": inv.created_at.isoformat() if inv.created_at else None,
        })
    return {"invites": out}


@router.post("/invites")
def create_invite(body: InviteCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    slug = body.slug.strip().lower()
    if not SLUG_RE.match(slug):
        raise HTTPException(status_code=400, detail="Slug must match [a-z0-9-]{8,64}")
    existing = db.execute(select(Invite).where(Invite.slug == slug)).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=400, detail="Slug already in use")
    inv = Invite(owner_user_id=user.id, slug=slug, cap=body.cap, used=0)
    db.add(inv)
    db.commit()
    db.refresh(inv)
    url = f"{settings.public_base_url.rstrip('/')}/join/{inv.slug}"
    return {"ok": True, "invite": {"id": inv.id, "slug": inv.slug, "cap": inv.cap, "used": inv.used, "url": url}}


@router.get("/invites/{slug}")
def get_invite_public(slug: str, db: Session = Depends(get_db)):
    inv = db.execute(select(Invite).where(Invite.slug == slug.strip().lower())).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Invite not found")
    owner = db.get(User, inv.owner_user_id)
    return {
        "slug": inv.slug,
        "cap": inv.cap,
        "used": inv.used,
        "available": inv.used < inv.cap,
        "owner_name": owner.display_name if owner else "Someone",
    }


class JoinBody(BaseModel):
    display_name: str | None = None


@router.post("/join/{slug}")
def join_invite(slug: str, body: JoinBody, db: Session = Depends(get_db)):
    # Public join endpoint: increments used and creates a lightweight user record (no auth session minted here except dev can login later)
    inv = db.execute(select(Invite).where(Invite.slug == slug.strip().lower())).scalar_one_or_none()
    if not inv:
        raise HTTPException(status_code=404, detail="Invite not found")
    if inv.used >= inv.cap:
        raise HTTPException(status_code=400, detail="Invite exhausted")
    inv.used += 1
    # Optionally create placeholder user record for tracking; not required but harmless
    db.commit()
    return {"ok": True, "slug": inv.slug, "used": inv.used, "cap": inv.cap, "next": "/login"}
