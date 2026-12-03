"""DB-backed scheduler: reminders, RSS digests and price/page watches.

Jobs live in the scheduled_jobs table, so they survive restarts. Runs inside
the web process in one small daemon thread (no model call, no extra service).
This is NOT Hermes cron: no terminal, no files, no model-written jobs.
"""
import hashlib
import json
import re
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import httpx

from ..db import SessionLocal
from ..models import ScheduledJob, User

TR = timezone(timedelta(hours=3))  # Istanbul has no DST since 2016
MIN_EVERY_MIN = 30
MAX_JOBS = 20
_DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_started = False


def _utcnow():
    return datetime.utcnow()


def _to_utc(local_naive: datetime) -> datetime:
    return (local_naive.replace(tzinfo=TR)).astimezone(timezone.utc).replace(tzinfo=None)


def next_after(schedule: str, after: datetime):
    """Next UTC-naive run strictly after `after`; None when a one-shot is past."""
    s = (schedule or "").strip().lower()
    kind, _, rest = s.partition(":")
    if kind == "every":
        m = re.fullmatch(r"(\d+)\s*(m|h)", rest)
        if not m:
            raise ValueError("every:30m veya every:2h bicimi")
        n = int(m.group(1)) * (60 if m.group(2) == "h" else 1)
        if n < MIN_EVERY_MIN or n > 60 * 24 * 7:
            raise ValueError("aralik en az 30 dakika, en cok 7 gun")
        return after + timedelta(minutes=n)
    local_after = after.replace(tzinfo=timezone.utc).astimezone(TR).replace(tzinfo=None)
    if kind == "daily":
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", rest)
        if not m or int(m.group(1)) > 23 or int(m.group(2)) > 59:
            raise ValueError("daily:HH:MM bicimi (Istanbul saati)")
        c = local_after.replace(hour=int(m.group(1)), minute=int(m.group(2)), second=0, microsecond=0)
        if c <= local_after:
            c += timedelta(days=1)
        return _to_utc(c)
    if kind == "weekly":
        m = re.fullmatch(r"(mon|tue|wed|thu|fri|sat|sun):(\d{1,2}):(\d{2})", rest)
        if not m or int(m.group(2)) > 23 or int(m.group(3)) > 59:
            raise ValueError("weekly:mon:HH:MM bicimi (Istanbul saati)")
        c = local_after.replace(hour=int(m.group(2)), minute=int(m.group(3)), second=0, microsecond=0)
        c += timedelta(days=(_DAYS.index(m.group(1)) - c.weekday()) % 7)
        if c <= local_after:
            c += timedelta(days=7)
        return _to_utc(c)
    if kind == "once":
        try:
            c = datetime.fromisoformat(rest.strip())
        except ValueError:
            raise ValueError("once:YYYY-MM-DDTHH:MM bicimi (Istanbul saati)")
        u = _to_utc(c.replace(tzinfo=None))
        return u if u > after else None
    raise ValueError("schedule: once:..., daily:HH:MM, weekly:mon:HH:MM veya every:Nm/Nh")


# ---------- job runners (return message text or None) ----------

def _get(url: str, limit=600_000) -> str:
    from .web_free import _public_url
    _public_url(url)
    with httpx.Client(timeout=20, trust_env=False, follow_redirects=False) as c:
        r = c.get(url, headers={"User-Agent": "Mozilla/5.0 (BasicInstinct scheduler)"})
        if r.status_code >= 300:
            raise RuntimeError("HTTP %s" % r.status_code)
        return r.text[:limit]


def _run_feed(job, p):
    feeds = [u for u in (p.get("feeds") or []) if isinstance(u, str)][:5]
    kws = [k.lower() for k in (p.get("keywords") or []) if isinstance(k, str)][:10]
    seen = set(p.get("seen") or [])
    out, fails = [], 0
    for url in feeds:
        try:
            root = ET.fromstring(_get(url))
        except Exception:
            fails += 1
            continue
        for it in list(root.iter("item"))[:30] + list(root.iter("{http://www.w3.org/2005/Atom}entry"))[:30]:
            title = (it.findtext("title") or it.findtext("{http://www.w3.org/2005/Atom}title") or "").strip()
            link = (it.findtext("link") or "").strip()
            if not link:
                le = it.find("{http://www.w3.org/2005/Atom}link")
                link = (le.get("href") if le is not None else "") or ""
            if not title or not link:
                continue
            h = hashlib.sha1(link.encode()).hexdigest()[:12]
            if h in seen:
                continue
            if kws and not any(k in title.lower() for k in kws):
                continue
            seen.add(h)
            out.append("• %s\n%s" % (title[:160], link))
    p["seen"] = list(seen)[-300:]
    if fails == len(feeds) and feeds:
        return None, "tum kaynaklar okunamadi"
    if not out:
        return None, "yeni haber yok"
    return "%s\n\n%s" % (job.title or "Haberler", "\n\n".join(out[:int(p.get("max") or 8)])), "%d yeni" % len(out)


def _run_price(job, p):
    txt = _get(p["url"])
    txt = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", txt)
    txt = re.sub(r"(?s)<[^>]+>", " ", txt)
    m = re.search(p["regex"], txt)
    if not m:
        return None, "desen sayfada bulunamadi (durum bilinmiyor)"
    raw = (m.group(1) if m.groups() else m.group(0)).strip()
    num = raw.replace(".", "").replace(",", ".") if re.search(r",\d{1,2}$", raw) else raw.replace(",", "")
    try:
        price = float(re.sub(r"[^\d.]", "", num))
    except ValueError:
        return None, "sayi okunamadi: " + raw[:30]
    p["last_price"] = price
    mx = p.get("max_price")
    if mx is not None and price <= float(mx) and p.get("last_alert") != price:
        p["last_alert"] = price
        return "%s\nFiyat %s (hedef %s veya alti)\n%s" % (job.title or "Fiyat", price, mx, p["url"]), "alarm %s" % price
    return None, "fiyat %s" % price


def _run_reminder(job, p):
    return "Hatirlatma: " + (p.get("text") or job.title), "gonderildi"


RUNNERS = {"reminder": _run_reminder, "feed": _run_feed, "price": _run_price}


def _deliver(user_id: str, text: str) -> bool:
    from ..config import get_settings
    from ..routers import telegram as tg
    db = SessionLocal()
    try:
        u = db.get(User, user_id)
        chat = (u.telegram_user_id or "") if u else ""
    finally:
        db.close()
    token = get_settings().telegram_bot_token
    if not (token and chat):
        return False
    r = tg._send(token, chat, text) or {}
    print("[scheduler] sendMessage ok=%s" % r.get("ok"), flush=True)
    return bool(r.get("ok"))


def tick():
    db = SessionLocal()
    try:
        now = _utcnow()
        jobs = db.query(ScheduledJob).filter(ScheduledJob.active == True, ScheduledJob.next_run <= now).limit(5).all()  # noqa: E712
        for j in jobs:
            late = (now - j.next_run) > timedelta(hours=2)
            try:
                p = json.loads(j.payload or "{}")
                msg, status = RUNNERS[j.kind](j, p)
                if msg and (not late or j.kind == "reminder" or j.schedule.startswith("once")):
                    ok = _deliver(j.user_id, msg)
                    status = status if ok else status + " (Telegram gonderilemedi)"
                j.payload = json.dumps(p)
            except Exception as e:
                status = "hata " + type(e).__name__
            j.last_run, j.last_status = now, status[:190]
            try:
                nxt = next_after(j.schedule, now)
            except ValueError:
                nxt = None
            j.next_run = nxt
            if nxt is None:
                j.active = False
            db.commit()
            print("[scheduler] job=%s kind=%s status=%s" % (j.id[:8], j.kind, j.last_status), flush=True)
    except Exception as e:
        db.rollback()
        print("[scheduler] tick error %s" % type(e).__name__, flush=True)
    finally:
        db.close()


def _loop():
    while True:
        time.sleep(30)
        tick()


def start():
    global _started
    if _started:
        return
    _started = True
    threading.Thread(target=_loop, name="scheduler", daemon=True).start()


# ---------- model-facing tools ----------

def schedule_create(db, user_id, kind="reminder", schedule="", title="", text="", feeds=None, keywords=None,
                    url="", regex="", max_price=None, **_):
    if kind not in RUNNERS:
        return {"error": "kind: reminder, feed veya price"}
    if db.query(ScheduledJob).filter(ScheduledJob.user_id == user_id, ScheduledJob.active == True).count() >= MAX_JOBS:  # noqa: E712
        return {"error": "en fazla %d aktif is" % MAX_JOBS}
    p = {}
    if kind == "reminder":
        if not text:
            return {"error": "text gerekli"}
        p = {"text": text[:500]}
    elif kind == "feed":
        feeds = feeds or []
        if isinstance(feeds, str):
            feeds = [feeds]
        if not feeds:
            return {"error": "feeds gerekli (RSS adresleri)"}
        try:
            from .web_free import _public_url
            for f in feeds[:5]:
                _public_url(f)
        except Exception as e:
            return {"error": str(e)[:150]}
        p = {"feeds": feeds[:5], "keywords": keywords or [], "max": 8}
    elif kind == "price":
        if not url or not regex:
            return {"error": "url ve regex gerekli (regex fiyat sayisini ilk grupta yakalamali)"}
        try:
            re.compile(regex)
            from .web_free import _public_url
            _public_url(url)
        except Exception as e:
            return {"error": "gecersiz url/regex: " + str(e)[:120]}
        p = {"url": url, "regex": regex, "max_price": max_price}
    try:
        nxt = next_after(schedule, _utcnow())
    except ValueError as e:
        return {"error": str(e)}
    if nxt is None:
        return {"error": "once zamani gecmis"}
    j = ScheduledJob(user_id=user_id, kind=kind, title=(title or text or kind)[:120], payload=json.dumps(p),
                     schedule=schedule.strip().lower(), next_run=nxt)
    db.add(j)
    db.commit()
    return {"ok": True, "id": j.id[:8], "next_run_istanbul": nxt.replace(tzinfo=timezone.utc).astimezone(TR).strftime("%Y-%m-%d %H:%M"),
            "note": "Modelsiz calisir, yeniden baslatmada kaybolmaz. Hermes cron degildir."}


def schedule_list(db, user_id, **_):
    rows = db.query(ScheduledJob).filter(ScheduledJob.user_id == user_id).order_by(ScheduledJob.created_at.desc()).limit(30).all()
    return {"jobs": [{"id": r.id[:8], "kind": r.kind, "title": r.title, "schedule": r.schedule, "active": r.active,
                      "next_run_istanbul": r.next_run.replace(tzinfo=timezone.utc).astimezone(TR).strftime("%Y-%m-%d %H:%M") if r.next_run else None,
                      "last_status": r.last_status} for r in rows]}


def schedule_delete(db, user_id, id="", **_):
    if len(id) < 4:
        return {"error": "id gerekli"}
    rows = [r for r in db.query(ScheduledJob).filter(ScheduledJob.user_id == user_id).all() if r.id.startswith(id)]
    if len(rows) != 1:
        return {"error": "tek bir is eslesmedi"}
    db.delete(rows[0])
    db.commit()
    return {"ok": True, "deleted": id}
