from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..db import get_db
from ..auth import get_current_user
from ..models import User, WorkerJob, VaultItem
from ..config import get_settings
import httpx

router = APIRouter(prefix="/worker", tags=["worker"])
settings = get_settings()


class WorkerJobCreate(BaseModel):
    goal: str
    session_id: str | None = None
    vault_handles: list[str] = []


class WorkerJobUpdate(BaseModel):
    status: str | None = None
    result: dict | None = None


@router.post("/jobs")
async def create_worker_job(body: WorkerJobCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = WorkerJob(
        user_id=user.id,
        goal=body.goal,
        session_id=body.session_id,
        vault_handles=body.vault_handles or [],
        status="queued",
        result={},
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    # Try to dispatch to worker service asynchronously-ish (best effort)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(f"{settings.worker_url.rstrip('/')}/run", json={"job_id": job.id})
        job.status = "running"
        db.commit()
    except Exception:
        # leave queued; worker can poll in future, but we at least created job
        pass
    return {"ok": True, "job_id": job.id, "status": job.status}


@router.get("/jobs/{job_id}")
def get_worker_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(WorkerJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "id": job.id,
        "status": job.status,
        "goal": job.goal,
        "result": job.result or {},
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


@router.get("/jobs/internal/{job_id}")
def get_worker_job_internal(job_id: str, db: Session = Depends(get_db)):
    # Internal endpoint for worker service (no user auth; network-isolated in compose)
    job = db.get(WorkerJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "id": job.id,
        "user_id": job.user_id,
        "status": job.status,
        "goal": job.goal,
        "session_id": job.session_id,
        "vault_handles": job.vault_handles or [],
        "result": job.result or {},
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


@router.post("/jobs/{job_id}/internal-update")
def internal_update_job(job_id: str, body: WorkerJobUpdate, db: Session = Depends(get_db)):
    # internal endpoint for worker to update status/result
    job = db.get(WorkerJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if body.status:
        job.status = body.status
    if body.result is not None:
        job.result = body.result
    db.commit()
    return {"ok": True}


class FillVaultBody(BaseModel):
    job_id: str
    handle: str  # vault item id/handle
    field_hint: str | None = None


@router.post("/fill_from_vault")
def fill_from_vault(body: FillVaultBody, db: Session = Depends(get_db)):
    # Internal server-side fill endpoint for worker: returns secret value only to worker process, never to model/user text
    job = db.get(WorkerJob, body.job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    # handle must be in allowed list for this job
    if body.handle not in (job.vault_handles or []):
        raise HTTPException(status_code=403, detail="Handle not allowed for this job")
    item = db.get(VaultItem, body.handle)
    if not item or item.user_id != job.user_id:
        raise HTTPException(status_code=404, detail="Vault item not found")
    from ..crypto import decrypt_text
    secret = decrypt_text(item.secret_ciphertext)
    return {"ok": True, "value": secret, "label": item.label, "meta": item.meta or {}}
