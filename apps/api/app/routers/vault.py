"""Vault CRUD. Secrets encrypted; GET returns only labels/kinds/handles/last4."""
import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..db import get_db
from ..auth import current_user
from ..models import User, VaultItem
from ..crypto import encrypt

router = APIRouter(prefix="/vault", tags=["vault"])


class VaultCreate(BaseModel):
    kind: str
    label: str
    data: dict


def _meta_and_secret(kind: str, data: dict):
    meta = {}
    secret_parts = {}
    if kind == "login":
        meta = {"url": data.get("url", ""), "username": data.get("username", "")}
        secret_parts = {"password": data.get("password", "")}
    elif kind == "card":
        num = str(data.get("number", ""))
        meta = {
            "holder": data.get("holder", ""),
            "last4": num[-4:],
            "exp_month": data.get("exp_month", ""),
            "exp_year": data.get("exp_year", ""),
        }
        secret_parts = {"number": num, "cvc": data.get("cvc", "")}
    elif kind == "personal":
        meta = {"subtype": data.get("kind", "note")}
        secret_parts = {"value": data.get("value", "")}
    else:  # agent
        meta = {"note": data.get("note", "")}
        secret_parts = {k: v for k, v in data.items() if k not in ("label",)}
    return json.dumps(meta), encrypt(json.dumps(secret_parts))


def _row(item: VaultItem) -> dict:
    return {
        "id": item.id,
        "kind": item.kind,
        "label": item.label,
        "meta": json.loads(item.meta or "{}"),
        "handle": f"vault:{item.id}",
    }


@router.get("")
def list_vault(user: User = Depends(current_user), db: Session = Depends(get_db)):
    items = db.query(VaultItem).filter(VaultItem.user_id == user.id).all()
    return {"items": [_row(i) for i in items]}


@router.post("")
def create(body: VaultCreate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.kind not in ("login", "card", "personal", "agent"):
        raise HTTPException(400, "invalid_kind")
    meta, secret = _meta_and_secret(body.kind, body.data)
    item = VaultItem(user_id=user.id, kind=body.kind, label=body.label, meta=meta, secret=secret)
    db.add(item)
    db.commit()
    return _row(item)


@router.delete("/{item_id}")
def delete(item_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    item = db.get(VaultItem, item_id)
    if not item or item.user_id != user.id:
        raise HTTPException(404, "not_found")
    db.delete(item)
    db.commit()
    return {"ok": True}
