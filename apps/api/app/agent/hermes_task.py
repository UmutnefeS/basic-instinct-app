"""Hand heavy build/automation jobs to the phone Hermes agent (free, background).

Runs in a worker thread so the Telegram chat is never blocked. The phone agent
API is reached over its Cloudflare quick tunnel (URL pushed by the phone, see
routers/relay.py). Nothing here reads or prints the API key.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time

import httpx

from ..db import SessionLocal
from ..models import ServiceSetting, Site, User

_RUNNING: dict[str, float] = {}
_LOCK = threading.Lock()
MAX_SECONDS = 900          # whole job
MAX_HTML = 400_000

GUARD = (
    "Sen telefondaki Hermes ajanısın ve Basic Instinct adına küçük bir görev yapıyorsun. Kurallar: "
    "yalnızca ~/hermes-tasks klasörü altında çalış; telefona zarar verebilecek, sistem ayarlarını değiştiren, "
    "silme/format/root komutları, banka veya kimlik bilgilerine erişim, kişisel dosya okuma, ücretli servis kullanma YASAK. "
    "İSTİSNA: görev açıkça istiyorsa Hermes skill'lerini kullanabilir ve YALNIZ `hermes cron` ile zamanlanmış iş oluşturabilir, listeleyebilir ve bu görevde oluşturduğun işi silebilirsin; "
    "cron işi küçük olmalı (en sık 30 dakikada bir), ücretsiz ve anahtar gerektirmeyen araçlarla çalışmalı, teslim hedefini görevde verilen telegram:<id> yap. Başka işleri silme veya değiştirme. "
    "ARAÇLARIN BAŞTAN ELİNDE: terminal, dosya, web, skills_list/skill_view ve `hermes cron`; araç var mı diye kullanıcıya sorma. "
    "Her görevde ÖNCE skills_list ile ilgili bir skill var mı bak; varsa onu kullan, yoksa terminalle yap. Hiçbir şeyi önceden 'yapamam' deme, önce dene ve ölç. "
    "Yalnız bu görevin kullanıcısı için çalış; başka kullanıcının geçmişini veya verisini kullanma. "
    "Görev bu kurallarla yapılamazsa nedenini söyle. Bitince Türkçe en çok 6 cümlelik kısa özet yaz. "
    "Görev bir web sayfası/uygulama ise tek dosyalık tam HTML'i (inline CSS/JS) yanıtın sonunda ```html ... ``` bloğu içinde ver; "
    "link, API anahtarı veya gizli bilgi yazma. Gerçekten çalıştırmadığın bir şeyi çalıştırdım deme."
)


def _endpoint():
    db = SessionLocal()
    try:
        row = db.get(ServiceSetting, "hermes_agent_base_url")
        base = (row.value or "").strip() if row else ""
    finally:
        db.close()
    # Live Hermes1 endpoint (Tailscale Funnel) wins; the DB row (old *.trycloudflare.com
    # URL pushed by the phone) is only a last-resort fallback. 2026-12-03.
    base = os.getenv("NOUS_RELAY_BASE_URL", "").strip() or os.getenv("HERMES_AGENT_BASE_URL", "").strip() or base
    key = os.getenv("HERMES_AGENT_API_KEY", "").strip() or os.getenv("NOUS_RELAY_API_KEY", "").strip()
    return base.rstrip("/"), key


def _telegram(user_id: str):
    from ..config import get_settings
    db = SessionLocal()
    try:
        u = db.get(User, user_id)
        chat = (u.telegram_user_id or "") if u else ""
    finally:
        db.close()
    return get_settings().telegram_bot_token, chat


def _notify(user_id: str, text: str, keyboard=None):
    from ..routers import telegram as tg
    token, chat = _telegram(user_id)
    if token and chat:
        tg._send(token, chat, text, keyboard)


def _stream(base: str, key: str, task: str) -> str:
    from ..providers import PROVIDERS
    models = PROVIDERS["nous"]["models"]
    body = {"model": models[0], "provider": "nous", "stream": True,
            "messages": [{"role": "system", "content": GUARD}, {"role": "user", "content": task}]}
    headers = {"Authorization": "Bearer " + key, "Content-Type": "application/json", "User-Agent": "HermesRelay/1.0"}
    parts, started = [], time.time()
    with httpx.Client(timeout=httpx.Timeout(connect=20, read=120, write=30, pool=20)) as c:
        with c.stream("POST", base + "/chat/completions", json=body, headers=headers) as r:
            if r.status_code >= 400:
                raise RuntimeError("http_%s" % r.status_code)
            for line in r.iter_lines():
                if time.time() - started > MAX_SECONDS:
                    raise TimeoutError("job_limit")
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    delta = json.loads(data)["choices"][0].get("delta") or {}
                except Exception:
                    continue
                if delta.get("content"):
                    parts.append(delta["content"])
    return "".join(parts).strip()


def _finish(user_id: str, text: str):
    m = re.search(r"```html\s*(.*?)```", text, re.S | re.I)
    summary = re.sub(r"```html.*?```", "", text, flags=re.S | re.I).strip()
    summary = re.sub(r"https?://\S+", "[link]", summary)[:1500] or "Görev tamamlandı."
    if m and "<" in m.group(1) and len(m.group(1)) <= MAX_HTML:
        db = SessionLocal()
        try:
            title = (re.search(r"(?is)<title>(.*?)</title>", m.group(1)) or [None, "Hermes sitesi"])[1].strip()[:200] or "Hermes sitesi"
            site = Site(user_id=user_id, title=title, html=m.group(1).strip(), status="draft", notified=True)
            db.add(site)
            db.commit()
            sid = site.id
        finally:
            db.close()
        _notify(user_id, "Telefondaki Hermes bitirdi:\n" + summary + "\n\nSite taslağı hazır: " + title +
                "\nYayınlarsan sadece sana özel gizli link veririm.",
                [[{"text": "Yayınla", "callback_data": "pub:go:" + sid}, {"text": "Vazgeç", "callback_data": "pub:no:" + sid}]])
    else:
        _notify(user_id, "Telefondaki Hermes bitirdi:\n" + summary)


def _worker(user_id: str, task: str):
    _t0 = time.time()
    print("[hermes_task] start chars=%d" % len(task), flush=True)
    try:
        base, key = _endpoint()
        if not base or not key:
            _notify(user_id, "Hermes görevi başlatılamadı: telefon bağlantı adresi veya anahtarı ayarlı değil. İş yapılmadı.")
            return
        try:
            text = _stream(base, key, task)
        except TimeoutError:
            _notify(user_id, "Hermes görevi 15 dakikada bitmedi, durdurdum. Sonuç yok; daha küçük bir görev dene.")
            return
        except (httpx.HTTPError, RuntimeError) as e:
            print("[hermes_task] failed %s %s" % (type(e).__name__, str(e)[:80]), flush=True)
            _notify(user_id, "Telefondaki Hermes'e ulaşamadım (telefon kapalı, internetsiz veya tünel yeniden başlıyor olabilir). "
                             "Görev yapılmadı, telefon açılınca tekrar dene.")
            return
        if not text:
            _notify(user_id, "Telefondaki Hermes boş yanıt verdi; görevin yapıldığını doğrulayamadım.")
            return
        _finish(user_id, text)
        print("[hermes_task] done ok=True seconds=%d reply_chars=%d" % (time.time() - _t0, len(text)), flush=True)
    except Exception as e:
        print("[hermes_task] error %s" % type(e).__name__, flush=True)
        _notify(user_id, "Hermes görevi beklenmedik şekilde hata verdi; sonuç yok.")
    finally:
        print("[hermes_task] end seconds=%d" % (time.time() - _t0), flush=True)
        with _LOCK:
            _RUNNING.pop(user_id, None)


def start(user_id: str, task: str) -> dict:
    task = (task or "").strip()
    if len(task) < 5 or len(task) > 3000:
        return {"error": "Görev metni 5-3000 karakter olmalı."}
    with _LOCK:
        if user_id in _RUNNING and time.time() - _RUNNING[user_id] < MAX_SECONDS + 60:
            return {"error": "Zaten çalışan bir Hermes görevi var; bitince haber verecek."}
        _RUNNING[user_id] = time.time()
    try:
        _db = SessionLocal()
        try:
            _u = _db.get(User, user_id)
            _tg = (_u.telegram_user_id or "") if _u else ""
        finally:
            _db.close()
        if _tg:
            task = task + "\n\n(Kullanıcının Telegram chat kimliği: telegram:" + _tg + " — cron teslim hedefi gerekiyorsa bunu kullan.)"
    except Exception:
        pass
    threading.Thread(target=_worker, args=(user_id, task), daemon=True).start()
    return {"started": True, "note": "Görev telefondaki Hermes'e arka planda verildi; bitince Telegram'a ayrı mesajla özet ve (varsa) site taslağı gelecek. "
                                     "Kullanıcıya sadece başlatıldığını söyle, sonuç uydurma."}
