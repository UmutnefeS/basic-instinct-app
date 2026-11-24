from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select, or_, and_
from ..db import get_db
from ..auth import get_current_user
from ..models import User, TrustedLink, Preference

router = APIRouter(prefix="/trusted", tags=["trusted"])


class RequestLinkBody(BaseModel):
    to_user_id: str | None = None
    to_email: str | None = None
    to_phone: str | None = None


class LinkActionBody(BaseModel):
    link_id: str


def _user_label(u: User | None):
    if not u:
        return {"id": None, "display_name": "Unknown"}
    return {"id": u.id, "display_name": u.display_name, "agent_email": f"{u.email_local_part}@mail.local" if u.email_local_part else None}


@router.get("")
def trusted_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    links = db.execute(select(TrustedLink).where(or_(TrustedLink.from_user_id == user.id, TrustedLink.to_user_id == user.id))).scalars().all()
    requests = []
    trusted_people = []
    blocked = []
    connections = []
    for l in links:
        other_id = l.to_user_id if l.from_user_id == user.id else l.from_user_id
        other = db.get(User, other_id)
        row = {
            "id": l.id,
            "from_user_id": l.from_user_id,
            "to_user_id": l.to_user_id,
            "status": l.status,
            "direction": "outgoing" if l.from_user_id == user.id else "incoming",
            "other": _user_label(other),
            "updated_at": l.updated_at.isoformat() if l.updated_at else None,
        }
        connections.append(row)
        if l.status == "pending" and l.to_user_id == user.id:
            requests.append(row)
        if l.status == "active":
            trusted_people.append(row)
        if l.status == "blocked":
            blocked.append(row)
        if l.status == "paused":
            # show in trusted/overview context as connection state too
            pass
    pref = db.execute(select(Preference).where(Preference.user_id == user.id)).scalar_one_or_none()
    return {
        "requests": requests,
        "trusted_people": trusted_people,
        "blocked": blocked,
        "connections": connections,
        "connections_paused": bool(pref.connections_paused) if pref else False,
    }


@router.post("/request")
def trusted_request(body: RequestLinkBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    target = None
    if body.to_user_id:
        target = db.get(User, body.to_user_id)
    elif body.to_phone:
        target = db.execute(select(User).where(User.phone == body.to_phone.strip())).scalar_one_or_none()
    elif body.to_email:
        local = body.to_email.split("@", 1)[0].strip().lower()
        target = db.execute(select(User).where(User.email_local_part == local)).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found")
    if target.id == user.id:
        raise HTTPException(status_code=400, detail="Cannot trust yourself")
    existing = db.execute(select(TrustedLink).where(
        or_(
            and_(TrustedLink.from_user_id == user.id, TrustedLink.to_user_id == target.id),
            and_(TrustedLink.from_user_id == target.id, TrustedLink.to_user_id == user.id),
        )
    )).scalar_one_or_none()
    if existing:
        if existing.status == "blocked":
            raise HTTPException(status_code=403, detail="Link is blocked")
        existing.status = "pending"
        existing.from_user_id = user.id
        existing.to_user_id = target.id
        db.commit()
        return {"ok": True, "link_id": existing.id, "status": existing.status}
    link = TrustedLink(from_user_id=user.id, to_user_id=target.id, status="pending")
    db.add(link)
    db.commit()
    db.refresh(link)
    return {"ok": True, "link_id": link.id, "status": link.status}


@router.post("/accept")
def trusted_accept(body: LinkActionBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.get(TrustedLink, body.link_id)
    if not link or link.to_user_id != user.id:
        raise HTTPException(status_code=404, detail="Request not found")
    link.status = "active"
    db.commit()
    return {"ok": True}


@router.post("/block")
def trusted_block(body: LinkActionBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    link = db.get(TrustedLink, body.link_id)
    if not link or (link.to_user_id != user.id and link.from_user_id != user.id):
        raise HTTPException(status_code=404, detail="Link not found")
    link.status = "blocked"
    db.commit()
    return {"ok": True}


@router.post("/pause")
def trusted_pause(body: LinkActionBody, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Pause/resume a specific connection, and also allow global pause via special id "global"
    if body.link_id == "global":
        pref = db.execute(select(Preference).where(Preference.user_id == user.id)).scalar_one_or_none()
        if not pref:
            pref = Preference(user_id=user.id, data={}, connections_paused=True)
            db.add(pref)
        else:
            pref.connections_paused = not bool(pref.connections_paused)
        db.commit()
        return {"ok": True, "connections_paused": pref.connections_paused}
    link = db.get(TrustedLink, body.link_id)
    if not link or (link.to_user_id != user.id and link.from_user_id != user.id):
        raise HTTPException(status_code=404, detail="Link not found")
    link.status = "paused" if link.status != "paused" else "active"
    db.commit()
    return {"ok": True, "status": link.status}
