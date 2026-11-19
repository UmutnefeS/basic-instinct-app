import re
import secrets
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..auth import current_user
from ..config import get_settings
from ..models import User, Invite

router = APIRouter(tags=["invites"])


class InviteCreate(BaseModel):
    slug: str | None = None


@router.get("/invites")
def list_invites(user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = db.query(Invite).filter(Invite.user_id == user.id).all()
    used = sum(i.used for i in items)
    return {
        "cap": get_settings().invite_cap,
        "used": used,
        "invites": [
            {"slug": i.slug, "used": i.used, "url": f"{get_settings().public_base_url}/join/{i.slug}"}
            for i in items
        ],
    }


@router.post("/invites")
def create_invite(body: InviteCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    slug = (body.slug or "").strip().lower()
    if not slug:
        slug = "friends-of-basic-instinct-" + secrets.token_hex(3)
    if not re.fullmatch(r"[a-z0-9-]{8,64}", slug):
        raise HTTPException(400, "slug must be 8-64 lowercase letters, numbers, or hyphens")
    if db.query(Invite).filter(Invite.slug == slug).first():
        raise HTTPException(409, "slug_taken")
    inv = Invite(user_id=user.id, slug=slug)
    db.add(inv)
    db.commit()
    return {"slug": slug, "url": f"{get_settings().public_base_url}/join/{slug}"}


@router.get("/join/{slug}")
def public_join(slug: str, db: Session = Depends(get_db)):
    inv = db.query(Invite).filter(Invite.slug == slug).first()
    if not inv:
        raise HTTPException(404, "invite_not_found")
    owner = db.get(User, inv.user_id)
    return {"valid": True, "slug": slug, "invited_by": owner.display_name if owner else ""}
