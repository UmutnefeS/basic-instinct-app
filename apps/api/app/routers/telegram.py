"""Telegram webhook: allowlist, /start binding, /model picker, root agent reply."""
import base64
import hashlib
import re
import httpx
from fastapi import APIRouter, BackgroundTasks, Request, HTTPException
from sqlalchemy.orm import Session
from ..db import SessionLocal
from ..config import get_settings
from ..models import User, Session as Sess, Site
from ..agent import root
from .. import hindsight
from ..agent import tools as agent_tools
from . import bot_group, bot_policy
from ..providers import PROVIDERS, provider_key, describe_current, current_pair, visible_models

router = APIRouter(prefix="/telegram", tags=["telegram"])
API = "https://api.telegram.org"


def _api(token: str, method: str, payload: dict):
    if not token:
        return None
    try:
        with httpx.Client(timeout=30) as client:
            r = client.post(f"{API}/bot{token}/{method}", json=payload)
            return r.json()
    except Exception:
        return None


def _send(token: str, chat_id, text: str, keyboard=None, reply_to=None):
    payload = {"chat_id": chat_id, "text": text[:4000]}
    if reply_to:
        payload["reply_to_message_id"] = reply_to
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": keyboard}
    return _api(token, "sendMessage", payload)


def _edit(token: str, chat_id, message_id, text: str, keyboard=None):
    if not chat_id or not message_id:
        return None
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text[:4000]}
    if keyboard:
        payload["reply_markup"] = {"inline_keyboard": keyboard}
    return _api(token, "editMessageText", payload)


def _send_photo(token: str, chat_id, content: bytes, ctype: str):
    if not token or not content:
        return None
    ext = "png" if "png" in ctype else ("gif" if "gif" in ctype else "jpg")
    try:
        with httpx.Client(timeout=60) as client:
            r = client.post(f"{API}/bot{token}/sendPhoto",
                            data={"chat_id": str(chat_id)},
                            files={"photo": ("image." + ext, content, ctype)})
            return r.json()
    except Exception:
        return None


# Models sometimes answer with a raw markdown/base64 image; Telegram would show
# it as a wall of text. Decode those into real photos instead.
_DATA_IMG_MD = re.compile(r"!\[[^\]]*\]\(\s*data:image/(png|jpe?g|gif|webp);base64,\s*([A-Za-z0-9+/=\s]+?)\s*\)")
_DATA_IMG_BARE = re.compile(r"data:image/(png|jpe?g|gif|webp);base64,([A-Za-z0-9+/=\s]{200,})")


def _strip_data_images(text: str):
    photos = []

    def take(m):
        try:
            raw = base64.b64decode(re.sub(r"\s+", "", m.group(2)))
        except Exception:
            raw = b""
        if 1000 < len(raw) <= 9_000_000:
            fmt = m.group(1).lower()
            photos.append((raw, "image/" + ("jpeg" if fmt in ("jpg", "jpeg") else fmt)))
        return ""

    text = _DATA_IMG_MD.sub(take, text)
    text = _DATA_IMG_BARE.sub(take, text)
    return text, photos


def _send_agent_reply(token: str, chat_id, text: str, user_id: str, reply_to=None):
    photos = agent_tools.PENDING_IMAGES.pop(user_id, [])
    cleaned, embedded = _strip_data_images(text or "")
    photos = embedded + photos
    if cleaned.strip():
        receipt = _send(token, chat_id, cleaned.strip(), reply_to=reply_to) or {}
        print('[telegram] sendMessage ok=%s message_id=%s' %
              (receipt.get('ok'), (receipt.get('result') or {}).get('message_id')), flush=True)
    for content, ctype in photos[:3]:
        receipt = _send_photo(token, chat_id, content, ctype) or {}
        print('[telegram] sendPhoto ok=%s message_id=%s bytes=%s' %
              (receipt.get('ok'), (receipt.get('result') or {}).get('message_id'), len(content)), flush=True)
        if not receipt.get('ok'):
            _send(token, chat_id, 'Görsel hazırlandı ama Telegram fotoğrafı kabul etmedi. Gönderim tamamlanmadı.')


def _answer(token: str, cb_id: str, text: str = ""):
    payload = {"callback_query_id": cb_id}
    if text:
        payload["text"] = text[:190]
    return _api(token, "answerCallbackQuery", payload)


def _provider_keyboard(user) -> list:
    cur_p = (user.model_provider or "") if user else ""
    rows = []
    for pid, p in PROVIDERS.items():
        if not provider_key(pid) or not visible_models(pid):
            continue
        label = p["label"]
        if pid == cur_p:
            label = label + " ✓"
        if not provider_key(pid) or not p.get("selectable", True):
            label += " (kapalı)"
        rows.append([{"text": label, "callback_data": "m:p:" + pid}])
    return rows


def _model_keyboard(pid: str) -> list:
    # Index-based callback data: model ids can exceed Telegram's 64-byte limit.
    rows = [[{"text": m, "callback_data": "m:s:" + pid + ":h" + hashlib.sha256(m.encode()).hexdigest()[:12]}]
            for i, m in enumerate(PROVIDERS[pid]["models"]) if m in visible_models(pid)]
    rows.append([{"text": "« Geri", "callback_data": "m:back"}])
    return rows


def _menu_text(user, s) -> str:
    model, label = current_pair(user, s)
    if user and user.model_provider == "nous" and user.model_name == "qwen/qwen4-max:free":
        return "Önceki Nous seçiminin ücretsiz dönemi bitti. Yeni bir ücretsiz model seç:"
    text = "Current model: " + model + "\nProvider: " + label + "\n\nSağlayıcı seç:"
    notes = [p["label"] + ": " + p["note"] for pid, p in PROVIDERS.items() if p.get("note") and visible_models(pid)]
    if notes:
        text += "\n\n" + "\n".join("• " + n for n in notes)
    return text


def _handle_callback(s, cb: dict):
    token = s.telegram_bot_token
    cb_id = cb.get("id", "")
    data = cb.get("data") or ""
    from_user = cb.get("from") or {}
    tg_id = str(from_user.get("id", ""))
    msg = cb.get("message") or {}
    chat_id = (msg.get("chat") or {}).get("id")
    message_id = msg.get("message_id")
    if not (data.startswith("m:") or data.startswith("pub:")):
        _answer(token, cb_id)
        return {"ok": True}
    if s.telegram_allowlist and tg_id not in s.telegram_allowlist:
        _answer(token, cb_id)
        return {"ok": True}
    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_user_id == tg_id).first()
        if not user:
            _answer(token, cb_id, "Önce Telegram'ı bağla: " + s.public_base_url + "/login")
            return {"ok": True}
        if data.startswith("pub:"):
            parts = data.split(":")
            if len(parts) != 3:
                _answer(token, cb_id)
                return {"ok": True}
            action, site_id = parts[1], parts[2]
            site = db.get(Site, site_id)
            if not site or site.user_id != user.id:
                _answer(token, cb_id, "Site bulunamadı")
                return {"ok": True}
            if site.status != "draft":
                _answer(token, cb_id, "Bu taslak zaten işlendi (" + site.status + ")")
                return {"ok": True}
            if action == "no":
                site.status = "discarded"
                db.commit()
                _edit(token, chat_id, message_id, "Vazgeçildi: " + site.title)
                _answer(token, cb_id)
                return {"ok": True}
            if action == "go":
                site.status = "published"
                site.url = s.public_base_url.rstrip("/") + "/sites/" + site.id
                db.commit()
                _edit(token, chat_id, message_id,
                      "Yayında: " + site.title + "\nLink (sadece senin oturumunla açılır, kimseyle paylaşma):\n" + site.url)
                _answer(token, cb_id, "Yayınlandı")
                return {"ok": True}
            _answer(token, cb_id)
            return {"ok": True}
        if data == "m:back":
            _edit(token, chat_id, message_id, _menu_text(user, s), _provider_keyboard(user))
            _answer(token, cb_id)
            return {"ok": True}
        parts = data.split(":", 3)
        if len(parts) == 3 and parts[1] == "p":
            pid = parts[2]
            p = PROVIDERS.get(pid)
            if not p:
                _answer(token, cb_id, "Bilinmeyen sağlayıcı")
                return {"ok": True}
            if not p.get("selectable", True) or not visible_models(pid):
                _answer(token, cb_id, "Ücretsiz kullanım doğrulanmadığı için seçime kapalı.")
                return {"ok": True}
            if not provider_key(pid):
                _answer(token, cb_id, p["label"] + " için API key tanımlı değil; henüz seçilemez.")
                return {"ok": True}
            _edit(token, chat_id, message_id, p["label"] + " — model seç:", _model_keyboard(pid))
            _answer(token, cb_id)
            return {"ok": True}
        if len(parts) == 4 and parts[1] == "s":
            pid = parts[2]
            p = PROVIDERS.get(pid)
            model = ""
            if p and parts[3].startswith("h"):
                model = next((m for m in visible_models(pid) if "h" + hashlib.sha256(m.encode()).hexdigest()[:12] == parts[3]), "")
            if not p or not model or model not in visible_models(pid):
                _answer(token, cb_id, "Bilinmeyen model")
                return {"ok": True}
            if not p.get("selectable", True) or not visible_models(pid):
                _answer(token, cb_id, "Ücretsiz kullanım doğrulanmadığı için seçime kapalı.")
                return {"ok": True}
            if not provider_key(pid):
                _answer(token, cb_id, p["label"] + " için API key tanımlı değil.")
                return {"ok": True}
            user.model_provider = pid
            user.model_name = model
            db.commit()
            msg = "Aktif model: " + model + " via " + p["label"]
            if p.get("note"):
                msg += "\nNot: " + p["note"]
            msg += "\nDeğiştirmek için /model"
            _edit(token, chat_id, message_id, msg)
            _answer(token, cb_id, "Kaydedildi")
            return {"ok": True}
        _answer(token, cb_id)
        return {"ok": True}
    finally:
        db.close()


# Telegram redelivers an update until the webhook answers 200 in time. A slow
# model call (the Nous phone relay allows up to 150s) used to block the
# handler, so Telegram retried and each retry sent another reply (2026-11-20).
# Now message handling runs in a background task and redeliveries are deduped.
_SEEN_UPDATE_IDS = {}


def _update_seen(update: dict) -> bool:
    uid = update.get("update_id")
    if uid is None:
        return False
    if uid in _SEEN_UPDATE_IDS:
        return True
    _SEEN_UPDATE_IDS[uid] = None
    if len(_SEEN_UPDATE_IDS) > 2000:
        _SEEN_UPDATE_IDS.pop(next(iter(_SEEN_UPDATE_IDS)))
    return False


@router.post("/webhook")
async def webhook(request: Request, background_tasks: BackgroundTasks):
    s = get_settings()
    if s.telegram_webhook_secret:
        got = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if got != s.telegram_webhook_secret:
            raise HTTPException(403, "bad_secret")
    update = await request.json()
    if _update_seen(update):
        return {"ok": True}  # redelivery of an update we already accepted
    cb = update.get("callback_query")
    if cb:
        return _handle_callback(s, cb)
    message = update.get("message")
    # Edited messages never initiate a send or a new owner relay.
    if not message:
        return {"ok": True}
    if (message.get("from") or {}).get("is_bot"):
        # Bot-sourced text never reaches the root agent. Narrow, tool-less path only.
        if update.get("message"):
            background_tasks.add_task(_handle_bot_message, s, message)
        return {"ok": True}
    background_tasks.add_task(_handle_message, s, message)
    return {"ok": True}


def _handle_bot_message(s, message: dict):
    def send(chat_id, text, reply_to):
        payload = {"chat_id": chat_id, "text": text[:600]}
        if reply_to:
            payload["reply_to_message_id"] = reply_to
        return _api(s.telegram_bot_token, "sendMessage", payload)
    try:
        bot_group.handle_bot_message(message, send)
    except Exception as e:
        print("[botgroup] error %s" % type(e).__name__, flush=True)


def _transcribe_voice(s, message: dict):
    """Telegram voice/audio -> Turkish text via Groq Whisper (free tier, no data retention by default). Text or None."""
    media = message.get("voice") or message.get("audio") or {}
    file_id = media.get("file_id")
    if not file_id or (media.get("file_size") or 0) > 20 * 1024 * 1024 or (media.get("duration") or 0) > 600:
        return None
    key = provider_key("groq")
    if not key or not s.telegram_bot_token:
        return None
    try:
        info = _api(s.telegram_bot_token, "getFile", {"file_id": file_id}) or {}
        path = (info.get("result") or {}).get("file_path")
        if not path:
            return None
        fname = path.rsplit("/", 1)[-1] or "voice.ogg"
        if fname.lower().endswith(".oga"):
            fname = fname[:-4] + ".ogg"  # Groq rejects the .oga extension Telegram uses for voice notes
        with httpx.Client(timeout=60) as client:
            audio = client.get(f"{API}/file/bot{s.telegram_bot_token}/{path}")
            audio.raise_for_status()
            r = client.post("https://api.groq.com/openai/v1/audio/transcriptions",
                            headers={"Authorization": "Bearer " + key},
                            data={"model": "whisper-large-v3-turbo", "language": "tr", "response_format": "json"},
                            files={"file": (fname, audio.content, media.get("mime_type") or "audio/ogg")})
            r.raise_for_status()
            text = (r.json().get("text") or "").strip()
        print("[voice] transcribed chars=%d" % len(text), flush=True)
        return text or None
    except Exception as e:
        print("[voice] failed %s" % type(e).__name__, flush=True)
        return None


def _tts_mp3(text: str):
    """Reply text -> MP3 bytes via Gemini TTS (free AI Studio key, voice Sulafat) + lameenc. None on any failure."""
    import io
    import wave
    spoken = re.sub(r"https?://\S+", "", text or "")
    spoken = re.sub(r"[*_`#>]+", "", spoken).strip()
    key = provider_key("gemini")
    if not spoken or len(spoken) > 1000 or not key:
        return None
    body = {"contents": [{"parts": [{"text": spoken}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Sulafat"}}}}}
    try:
        import lameenc
        with httpx.Client(timeout=60) as client:
            data = None
            for model in ("gemini-3.8-flash-tts", "gemini-2.5-flash-preview-tts"):
                r = client.post("https://generativelanguage.googleapis.com/v1beta/models/" + model + ":generateContent",
                                headers={"x-goog-api-key": key, "Content-Type": "application/json"}, json=body)
                if r.status_code < 300:
                    data = r.json()
                    break
        inline = data["candidates"][0]["content"]["parts"][0]["inlineData"]
        raw = base64.b64decode(inline["data"])
        if raw[:4] == b"RIFF":
            w = wave.open(io.BytesIO(raw), "rb")
            pcm, rate, ch = w.readframes(w.getnframes()), w.getframerate(), w.getnchannels()
        else:  # raw 24 kHz 16-bit mono PCM
            pcm, rate, ch = raw, 24000, 1
        enc = lameenc.Encoder()
        enc.set_bit_rate(48)
        enc.set_in_sample_rate(rate)
        enc.set_channels(ch)
        enc.set_quality(2)
        mp3 = bytes(enc.encode(pcm) + enc.flush())
        print("[tts] ok bytes=%d" % len(mp3), flush=True)
        return mp3 if len(mp3) > 1000 else None
    except Exception as e:
        print("[tts] failed %s" % type(e).__name__, flush=True)
        return None


def _send_voice(token: str, chat_id, mp3: bytes, reply_to=None):
    try:
        with httpx.Client(timeout=60) as client:
            r = client.post(f"{API}/bot{token}/sendVoice", data={"chat_id": str(chat_id), **({"reply_to_message_id": str(reply_to)} if reply_to else {})},
                            files={"voice": ("cevap.mp3", mp3, "audio/mpeg")})
            ok = (r.json() or {}).get("ok")
        print("[tts] sendVoice ok=%s" % ok, flush=True)
        return bool(ok)
    except Exception as e:
        import traceback
        print("[tts] sendVoice failed %s %s" % (type(e).__name__, str(e)[:150]), flush=True)
        print("[tts] tb " + " | ".join(traceback.format_exc().splitlines()[-4:])[:400], flush=True)
    return False


def _handle_message(s, message: dict):
    chat_id = message["chat"]["id"]
    from_user = message.get("from", {})
    tg_id = str(from_user.get("id", ""))
    text = message.get("text", "")
    voice = bool(not text and (message.get("voice") or message.get("audio")))

    if s.telegram_allowlist and tg_id not in s.telegram_allowlist:
        return {"ok": True}  # drop silently

    # In groups, answer only when explicitly tagged (@bot or /cmd@bot). Private chats unchanged.
    if (message.get("chat") or {}).get("type") in ("group", "supergroup"):
        handle = (s.telegram_bot_username or "Instinctbasic_bot").lstrip("@").lower()
        addressed = bot_policy.first_is_self(message) if bot_policy.in_test(message) else re.search(r"@" + re.escape(handle) + r"\b", text, re.I) is not None
        if not addressed:
            return {"ok": True}

    if bot_policy.in_test(message):
        if not bot_policy.first_is_self(message):
            return {"ok": True}
        def relay_send(cid, content, reply_to):
            return _send(s.telegram_bot_token, cid, content, reply_to=reply_to)
        if bot_policy.handle_owner_relay(message, relay_send):
            return {"ok": True}
        clock = bot_policy.clock_answer(text)
        if clock:
            _send(s.telegram_bot_token, chat_id, clock, reply_to=message.get("message_id"))
            return {"ok": True}

    db: Session = SessionLocal()
    try:
        user = db.query(User).filter(User.telegram_user_id == tg_id).first()
        if text.startswith("/start"):
            payload = text.split(" ", 1)[1].strip() if " " in text else ""
            sess = db.query(Sess).filter(Sess.nonce == payload).first() if payload else None
            if sess:
                u = db.get(User, sess.user_id)
                if u:
                    u.telegram_user_id = tg_id
                    u.telegram_username = from_user.get("username", "")
                    db.commit()
                    _send(s.telegram_bot_token, chat_id, f"Linked to {u.display_name}'s workspace. You can talk to me now.")
                    return {"ok": True}
            _send(s.telegram_bot_token, chat_id, f"Welcome to Basic Instinct. Log in at {s.public_base_url}/login then link Telegram from Preferences.")
            return {"ok": True}
        if not user:
            _send(s.telegram_bot_token, chat_id, f"I don't know you yet. Log in at {s.public_base_url}/login and link Telegram from Preferences.")
            return {"ok": True}
        if voice:
            heard = _transcribe_voice(s, message)
            if not heard:
                _send(s.telegram_bot_token, chat_id, "Ses çözülemedi, sesli mesajı yazıya çeviremedim. Lütfen yazarak dene.",
                      reply_to=message.get("message_id"))
                return {"ok": True}
            text = heard
            _send(s.telegram_bot_token, chat_id, "🎤 Anladığım: " + heard[:500], reply_to=message.get("message_id"))
        # Ortak hafiza kisayollari: !k <metin> kaydeder, !h <soru> hatirlar.
        # Baska mesajlarda hafiza okunmaz/yazilmaz (sadece bu iki onek).
        mem = text.strip()
        if mem[:2].lower() in ("!k", "!h"):
            kind = mem[:2].lower()
            rest = mem[2:].strip()
            reply_to = message.get("message_id")
            if not rest:
                _send(s.telegram_bot_token, chat_id,
                      "Kullanım: !k <kaydedilecek metin> ya da !h <sorulacak şey>", reply_to=reply_to)
                return {"ok": True}
            if not hindsight.configured():
                _send(s.telegram_bot_token, chat_id, "hafıza şu an erişilemiyor", reply_to=reply_to)
                return {"ok": True}
            if kind == "!k":
                saved = hindsight.retain(rest)
                _send(s.telegram_bot_token, chat_id,
                      "Kaydettim." if saved else "hafıza şu an erişilemiyor", reply_to=reply_to)
            else:
                hits = hindsight.recall(rest)
                if hits is None:
                    answer = "hafıza şu an erişilemiyor"
                elif not hits:
                    answer = "Hafızada bununla ilgili bir kayıt bulamadım."
                else:
                    answer = " ".join(hits)[:700]
                _send(s.telegram_bot_token, chat_id, answer, reply_to=reply_to)
            return {"ok": True}
        cmd = text.strip().split(" ", 1)[0].split("@", 1)[0].lower()
        if cmd == "/model":
            _send(s.telegram_bot_token, chat_id, _menu_text(user, s), _provider_keyboard(user))
            return {"ok": True}
        user_id = user.id
        reply = root.run(db, user, text)
        if bot_policy.in_test(message):
            reply = reply.replace("@", "")
        voice_sent = False
        if (voice and reply and len(reply) <= 1000 and "data:image" not in reply
                and not agent_tools.PENDING_IMAGES.get(user_id)):
            mp3 = _tts_mp3(reply)
            if mp3:
                voice_sent = _send_voice(s.telegram_bot_token, chat_id, mp3, reply_to=message.get("message_id"))
        if not voice_sent:  # long reply, TTS or sendVoice failure, or images: text as before
            _send_agent_reply(s.telegram_bot_token, chat_id, reply, user_id, reply_to=message.get("message_id"))
        # The model call above can hold this session open for a long time and the
        # DB may drop the idle connection (PendingRollbackError, 1 Dec 2026). End any
        # failed transaction first, and never let the draft notice break the reply.
        try:
            db.rollback()
            drafts = db.query(Site).filter(Site.user_id == user_id, Site.status == "draft",
                                           Site.notified == False).all()  # noqa: E712
            for d in drafts:
                d.notified = True
                db.commit()
                _send(s.telegram_bot_token, chat_id,
                      "Site hazır: " + d.title + "\nYayınlarsan sadece sana özel, gizli bir link veririm.",
                      [[{"text": "Yayınla", "callback_data": "pub:go:" + d.id},
                        {"text": "Vazgeç", "callback_data": "pub:no:" + d.id}]])
        except Exception as e:
            print("[telegram] draft notice skipped: %s" % type(e).__name__)
            try:
                db.rollback()
            except Exception:
                pass
        return {"ok": True}
    finally:
        db.close()
