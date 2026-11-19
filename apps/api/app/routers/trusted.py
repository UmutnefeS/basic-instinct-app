from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..auth import current_user
from ..models import User, TrustedLink

router = APIRouter(prefix="/trusted", tags=["trusted"])


class RequestBody(BaseModel):
    to_user_id: str | None = None
    handle: str | None = None


class PauseBody(BaseModel):
    paused: bool


@router.get("")
def list_trusted(user: User = Depends(current_user), db: Session = Depends(get_db)):
    links = db.query(TrustedLink).filter(TrustedLink.from_user_id == user.id).all()
    def row(l):
        other = db.get(User, l.to_user_id) if l.to_user_id else None
        return {"id": l.id, "status": l.status, "handle": l.to_handle or (other.display_name if other else ""), "to_user_id": l.to_user_id}
    return {
        "requests": [row(l) for l in links if l.status == "pending"],
        "trusted": [row(l) for l in links if l.status == "active"],
        "blocked": [row(l) for l in links if l.status == "blocked"],
        "connections_paused": user.connections_paused,
    }


@router.post("/request")
def request(body: RequestBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    to_id = body.to_user_id or ""
    if not to_id and body.handle:
        other = db.query(User).filter(User.display_name == body.handle).first()
        to_id = other.id if other else ""
    link = TrustedLink(from_user_id=user.id, to_user_id=to_id, to_handle=body.handle or "", status="pending")
    db.add(link)
    db.commit()
    return {"id": link.id, "status": "pending"}


@router.post("/{link_id}/accept")
def accept(link_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    link = db.get(TrustedLink, link_id)
    if not link:
        raise HTTPException(404, "not_found")
    link.status = "active"
    db.commit()
    return {"ok": True}


@router.post("/{link_id}/block")
def block(link_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    link = db.get(TrustedLink, link_id)
    if not link:
        raise HTTPException(404, "not_found")
    link.status = "blocked"
    db.commit()
    return {"ok": True}


@router.post("/pause")
def pause(body: PauseBody, user: User = Depends(current_user), db: Session = Depends(get_db)):
    user.connections_paused = body.paused
    db.commit()
    return {"ok": True, "paused": body.paused}
