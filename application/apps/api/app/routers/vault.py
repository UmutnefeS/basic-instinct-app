from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..db import get_db
from ..auth import get_current_user
from ..models import User, VaultItem
from ..crypto import encrypt_text

router = APIRouter(prefix="/vault", tags=["vault"])


class VaultItemCreate(BaseModel):
    section: str  # logins/cards/personal/agent
    label: str = ""
    meta: dict = {}
    secret: str = ""  # raw secret value; encrypted at rest


class VaultItemUpdate(BaseModel):
    label: str | None = None
    meta: dict | None = None
    secret: str | None = None


def _safe_item(item: VaultItem):
    return {
        "id": item.id,
        "section": item.section,
        "label": item.label,
        "meta": item.meta or {},
        "has_secret": bool(item.secret_ciphertext),
        "created_at": item.created_at.isoformat() if item.created_at else None,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }


@router.get("")
def list_vault(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    items = db.execute(select(VaultItem).where(VaultItem.user_id == user.id).order_by(VaultItem.created_at.desc())).scalars().all()
    sections = {"logins": [], "cards": [], "personal": [], "agent": []}
    for it in items:
        sections.setdefault(it.section, []).append(_safe_item(it))
    return {
        "sections": sections,
        "counts": {k: len(v) for k, v in sections.items()},
        "agent_items_count": len(sections.get("agent", [])),
    }


@router.post("")
def create_vault_item(body: VaultItemCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    section = body.section.strip().lower()
    if section not in {"logins", "cards", "personal", "agent"}:
        raise HTTPException(status_code=400, detail="Invalid section")
    item = VaultItem(
        user_id=user.id,
        section=section,
        label=body.label.strip(),
        meta=body.meta or {},
        secret_ciphertext=encrypt_text(body.secret or ""),
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"ok": True, "item": _safe_item(item)}


@router.get("/{item_id}")
def get_vault_item(item_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(VaultItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Not found")
    # GET never returns raw secrets
    return {"item": _safe_item(item)}


@router.put("/{item_id}")
def update_vault_item(item_id: str, body: VaultItemUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(VaultItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Not found")
    if body.label is not None:
        item.label = body.label.strip()
    if body.meta is not None:
        item.meta = body.meta
    if body.secret is not None:
        item.secret_ciphertext = encrypt_text(body.secret)
    db.commit()
    db.refresh(item)
    return {"ok": True, "item": _safe_item(item)}


@router.delete("/{item_id}")
def delete_vault_item(item_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = db.get(VaultItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Not found")
    db.delete(item)
    db.commit()
    return {"ok": True}
