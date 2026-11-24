from __future__ import annotations
import json
from typing import Any, Callable
from sqlalchemy.orm import Session
from sqlalchemy import select, desc
from ..models import User, VaultItem, MailMessage, Preference, TrustedLink, AgentAction, WorkerJob
from ..crypto import decrypt_text
from ..connectors import get_connector
from ..config import get_settings
import httpx

settings = get_settings()


class ToolError(Exception):
    pass


def tool_vault_list(db: Session, user_id: str, section: str | None = None):
    q = select(VaultItem).where(VaultItem.user_id == user_id)
    if section:
        q = q.where(VaultItem.section == section)
    items = db.execute(q.order_by(desc(VaultItem.created_at))).scalars().all()
    # never return raw secrets
    return {
        "items": [
            {"id": i.id, "section": i.section, "label": i.label, "meta": i.meta or {}, "has_secret": bool(i.secret_ciphertext)}
            for i in items
        ]
    }


def _connector_call(provider: str, action: str, params: dict, db: Session, user_id: str):
    conn = get_connector(provider)
    if not conn:
        raise ToolError(f"Unknown connector {provider}")
    missing = conn.missing_env()
    if missing:
        return {"error": "missing_env", "provider": provider, "missing": missing}
    acct = conn.get_account(db, user_id)
    if not acct or acct.status != "connected":
        return {"error": "not_connected", "provider": provider}
    try:
        return conn.read(action, params, db, user_id)
    except NotImplementedError as e:
        return {"error": "not_implemented", "detail": str(e)}
    except Exception as e:
        return {"error": "connector_error", "detail": str(e)}


def gmail_search(db, user_id, q: str = ""): return _connector_call("google", "gmail_search", {"q": q}, db, user_id)
def gmail_get(db, user_id, id: str): return _connector_call("google", "gmail_get", {"id": id}, db, user_id)
def calendar_upcoming(db, user_id): return _connector_call("google", "calendar_upcoming", {}, db, user_id)
def drive_search(db, user_id, q: str = ""): return _connector_call("google", "drive_search", {"q": q}, db, user_id)
def outlook_search(db, user_id, q: str = ""): return _connector_call("outlook", "outlook_search", {"q": q}, db, user_id)
def linear_search(db, user_id, q: str = ""): return _connector_call("linear", "linear_search", {"q": q}, db, user_id)
def linear_create_issue(db, user_id, title: str, team_id: str, description: str = ""):
    return _connector_call("linear", "linear_create_issue", {"title": title, "team_id": team_id, "description": description}, db, user_id)
def notion_search(db, user_id, q: str = ""): return _connector_call("notion", "notion_search", {"q": q}, db, user_id)
def github_search(db, user_id, q: str, kind: str = "repositories"):
    return _connector_call("github", "github_search", {"q": q, "kind": kind}, db, user_id)
def github_get_file(db, user_id, repo: str, path: str, ref: str | None = None):
    return _connector_call("github", "github_get_file", {"repo": repo, "path": path, "ref": ref}, db, user_id)
def slack_search(db, user_id, q: str = ""): return _connector_call("slack", "slack_search", {"q": q}, db, user_id)

# slack_post is confirm-gated in agent layer; execution helper:
def slack_post_execute(db, user_id, channel: str, text: str):
    return _connector_call("slack", "slack_post", {"channel": channel, "text": text}, db, user_id)

def granola_list_notes(db, user_id):
    return _connector_call("granola", "granola_list_notes", {}, db, user_id)


def mail_inbox(db: Session, user_id: str, limit: int = 20):
    msgs = db.execute(select(MailMessage).where(MailMessage.user_id == user_id).order_by(desc(MailMessage.created_at)).limit(limit)).scalars().all()
    return {"messages": [{"id": m.id, "direction": m.direction, "from": m.from_addr, "to": m.to_addr, "subject": m.subject, "body_text": m.body_text[:2000], "status": m.status, "created_at": m.created_at.isoformat() if m.created_at else None} for m in msgs]}


def mail_read(db: Session, user_id: str, message_id: str):
    m = db.get(MailMessage, message_id)
    if not m or m.user_id != user_id:
        return {"error": "not_found"}
    return {"id": m.id, "direction": m.direction, "from": m.from_addr, "to": m.to_addr, "subject": m.subject, "body_text": m.body_text, "status": m.status, "created_at": m.created_at.isoformat() if m.created_at else None}


def mail_send_prepare(db: Session, user_id: str, to: str, subject: str, body_text: str):
    # returns action payload needing confirmation
    return {"needs_confirmation": True, "action_type": "mail_send", "payload": {"to": to, "subject": subject, "body_text": body_text}}


async def mail_send_execute(db: Session, user_id: str, to: str, subject: str, body_text: str):
    user = db.get(User, user_id)
    if not user:
        return {"error": "user_not_found"}
    from_addr = f"{user.email_local_part}@mail.{settings.app_domain}" if user.email_local_part else f"user@mail.{settings.app_domain}"
    status = "dry-run"
    meta = {}
    try:
        if settings.resend_api_key:
            async with httpx.AsyncClient(timeout=20) as client:
                r = await client.post("https://api.resend.com/emails", headers={"Authorization": f"Bearer {settings.resend_api_key}"}, json={"from": from_addr, "to": [to], "subject": subject, "text": body_text})
                if r.status_code >= 300:
                    raise RuntimeError(r.text[:200])
                meta = {"provider": "resend", "id": r.json().get("id")}
                status = "sent"
        elif settings.smtp_url:
            import aiosmtplib
            from email.message import EmailMessage
            from urllib.parse import urlparse
            msg = EmailMessage()
            msg["From"] = from_addr
            msg["To"] = to
            msg["Subject"] = subject
            msg.set_content(body_text)
            u = urlparse(settings.smtp_url)
            await aiosmtplib.send(msg, hostname=u.hostname or "localhost", port=u.port or 587, username=u.username, password=u.password, start_tls=(u.scheme == "smtp"), use_tls=(u.scheme == "smtps"))
            status = "sent"
            meta = {"provider": "smtp"}
        else:
            status = "dry-run"
            meta = {"provider": "dry-run", "note": "dry-run outbox"}
    except Exception as e:
        status = "failed"
        meta = {"error": str(e)}
    rec = MailMessage(user_id=user_id, direction="outbound", from_addr=from_addr, to_addr=to, subject=subject, body_text=body_text, status=status, raw_meta=meta)
    db.add(rec)
    db.commit()
    return {"ok": status in ("sent", "dry-run"), "status": status, "message_id": rec.id, "meta": meta}


def remember_preference(db: Session, user_id: str, key: str, value: Any):
    pref = db.execute(select(Preference).where(Preference.user_id == user_id)).scalar_one_or_none()
    if not pref:
        pref = Preference(user_id=user_id, data={}, connections_paused=False)
        db.add(pref)
    data = dict(pref.data or {})
    data[key] = value
    pref.data = data
    db.commit()
    return {"ok": True, "key": key}


def draft_reply(context: str, intent: str = ""):
    # simple helper (LLM-less fallback) - root agent can also draft; keep deterministic
    base = intent.strip() or "Thanks for the message."
    if context:
        base = f"{base}\n\nContext noted."
    return {"draft": base}


async def browser_task(db: Session, user_id: str, goal: str, session_id: str | None = None, vault_handles: list[str] | None = None):
    job = WorkerJob(user_id=user_id, goal=goal, session_id=session_id, vault_handles=vault_handles or [], status="queued")
    db.add(job)
    db.commit()
    db.refresh(job)
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            await client.post(f"{settings.worker_url.rstrip('/')}/run", json={"job_id": job.id})
        job.status = "running"
        db.commit()
    except Exception:
        pass
    return {"ok": True, "job_id": job.id, "status": job.status}


async def a2a_send(db: Session, from_user_id: str, to_user_id: str, text: str):
    # reuse a2a router logic inline for tool call simplicity
    sender = db.get(User, from_user_id)
    target = db.get(User, to_user_id)
    if not sender or not target:
        return {"error": "user_not_found"}
    link = db.execute(select(TrustedLink).where(
        ((TrustedLink.from_user_id == sender.id) & (TrustedLink.to_user_id == target.id)) |
        ((TrustedLink.from_user_id == target.id) & (TrustedLink.to_user_id == sender.id))
    )).scalar_one_or_none()
    if not link or link.status != "active":
        return {"error": "no_active_trusted_link"}
    sp = db.execute(select(Preference).where(Preference.user_id == sender.id)).scalar_one_or_none()
    tp = db.execute(select(Preference).where(Preference.user_id == target.id)).scalar_one_or_none()
    if (sp and sp.connections_paused) or (tp and tp.connections_paused):
        return {"error": "connections_paused"}
    if not target.telegram_chat_id:
        return {"error": "target_no_telegram"}
    if not settings.telegram_bot_token:
        return {"error": "telegram_token_missing"}
    msg_text = f"From {sender.display_name}'s agent:\n{text}"
    async with httpx.AsyncClient(timeout=15) as client:
        r = await client.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage", json={"chat_id": target.telegram_chat_id, "text": msg_text})
        if r.status_code >= 300:
            return {"error": "telegram_send_failed", "detail": r.text[:200]}
    return {"ok": True, "delivered": True}


async def hermes_task(db, user_id, goal: str):
    import asyncio, os, time, uuid
    from pathlib import Path
    jobs=Path(os.environ.get("HERMES_JOBS_DIR", "/app/jobs"));jobs.mkdir(exist_ok=True)
    jid="job-"+uuid.uuid4().hex[:8]
    (jobs / (jid + ".owner.json")).write_text(json.dumps({"user_id": str(user_id)}))
    instruction="\n\nTeslim: Türkçe kısa teslim notu yaz: ne yapıldı, gerçek dosya adı, nasıl çalıştırılır. Tek HTML uygulamasında ayrıca README dosyası üretme; diğer projelerde README yaz. Ham diff veya kodu son yanıta dökme. Tüm teslim dosyalarını yalnız bu çalışma klasöründe tut. Kullanıcı platform belirtmediyse basit arayüz uygulamalarında telefonda da açılan tek HTML dosyasını tercih et. Test yapmadıysan test edildi deme."
    (jobs/(jid+".md")).write_text((goal or "")[:8000]+instruction)
    deadline=time.monotonic()+1260
    while time.monotonic()<deadline:
        manifest=jobs/(jid+".summary.json")
        if manifest.exists():
            data=json.loads(manifest.read_text());data['job']=jid
            artifact=data.get('artifact')
            if artifact and data.get('status') == 'done':
                candidate = (jobs / artifact).resolve()
                if candidate.is_relative_to(jobs.resolve()) and candidate.is_file() and candidate.suffix.lower() in ('.html', '.htm'):
                    base = 'https://3000-agq7k45du5a4hci3vnyiuy3k2a.instabox.tech'
                    data['app_url'] = generated_app_url(jobs,jid)
                    data['summary'] = "Yayında: " + candidate.name + "\nÖzel link: " + data['app_url'] + "\nKod gerekmez. Linki bilen açabilir; kimseyle paylaşma. Özel makine erişimi bu linkte bulunur.\nİnternet erişimi güvenlik için kapalıdır; çalışma testi ayrıca doğrulanmadı."
                    return data
            if artifact:
                path=(jobs/artifact).resolve()
                if path.is_relative_to(jobs.resolve()) and path.is_file() and path.stat().st_size<=20_000_000:
                    user=db.get(User,user_id)
                    if user and user.phone=="+905432034702" and str(user.telegram_chat_id)=="5080185444":
                        try:
                            async with httpx.AsyncClient(timeout=60) as client:
                                with path.open('rb') as f:
                                    response=await client.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendDocument",data={"chat_id":str(user.telegram_chat_id),"caption":"Hazırlanan dosya"},files={"document":(path.name,f,"application/octet-stream")})
                            data['document_sent']=response.status_code==200 and response.json().get('ok') is True
                            receipt = response.json() if response.status_code == 200 else {}
                            result = receipt.get("result") or {}
                            record = {"ok": data["document_sent"], "message_id": result.get("message_id"), "date": result.get("date"), "filename": (result.get("document") or {}).get("file_name"), "bytes": (result.get("document") or {}).get("file_size")}
                            (jobs / (jid + ".telegram.json")).write_text(json.dumps(record))
                        except Exception:data['document_sent']=False
                    else:data['document_sent']=False
                else:data['document_sent']=False
                data['summary']+=('\nDosya belge olarak gönderildi.' if data.get('document_sent') else '\nDosya gönderilemedi. Teslim tamamlanmadı; yeniden göndermeyi deneyebiliriz.')
            return data
        await asyncio.sleep(2)
    return {"status":"timeout","job":jid}

def generated_app_url(jobs,jid):
    import secrets,hashlib,os
    record=jobs/(jid+'.capability.json')
    if record.exists():token=json.loads(record.read_text())['token']
    else:
        token=secrets.token_urlsafe(32)
        fd=os.open(record,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump({'token':token},f)
    directory=jobs/'app-capabilities';directory.mkdir(exist_ok=True,mode=0o700)
    (directory/(hashlib.sha256(token.encode()).hexdigest()+'.json')).write_text(json.dumps({'job':jid}))
    from urllib.parse import urlencode
    gateway=json.loads((jobs/'.private-gateway.json').read_text())['token']
    return 'https://3000-agq7k45du5a4hci3vnyiuy3k2a.instabox.tech/api/apps/'+token+'?'+urlencode({'_token':gateway})
