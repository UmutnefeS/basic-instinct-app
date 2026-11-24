from __future__ import annotations
import json
import os
import httpx
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..config import get_settings
from ..models import User, TelegramLinkCode, AgentAction, Preference
from . import tools as T
from . import web_free as W
from . import hermes_web as HW
from . import hermes_chat as HC

settings = get_settings()

ROOT_PROMPT_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "..", "prompts", "ROOT.md")
# in container, prompts mounted at /app/prompts; fallback to relative
PROMPT_CANDIDATES = ["/app/prompts/ROOT.md", os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../prompts/ROOT.md"))]


def load_root_prompt() -> str:
    for p in PROMPT_CANDIDATES:
        try:
            with open(p, "r", encoding="utf-8") as f:
                return f.read()
        except Exception:
            continue
    return "You are Basic Instinct, a personal agent on Telegram."


import contextvars
_OWNER_MSG_ID = contextvars.ContextVar('owner_msg_id', default=None)

async def tg_send_message(chat_id: str | int, text: str, reply_markup: dict | None = None, *, owner_target: str | None = None, relay_only: bool = False):
    if not settings.telegram_bot_token:
        return None
    from .hermes_delivery import telegram_chunks
    async with httpx.AsyncClient(timeout=20) as client:
        from .group_guard import GROUP_ID, reserve, clean
        if str(chat_id) == GROUP_ID:
            from .group_guard import clean_keep, reserve_directed_hop, duplicate_mention
            text = clean_keep(text)
            if owner_target in ("Hermes1_instinct1_bot", "Hermes_render_bot") and ("@"+owner_target).lower() not in text.lower():
                text = "@" + owner_target + " " + text
        if str(chat_id) == GROUP_ID:
            from .group_guard import split_messages
            texts = []
            for part in ([text] if relay_only else split_messages(text)):
                if "@" in part and (duplicate_mention(part) or not reserve_directed_hop()):
                    part = part.replace("@", "")
                texts.append(part)
            chunks = []
            for part in texts:
                chunks.extend(list(telegram_chunks(part))[:2])
            chunks = chunks[:4]
        else:
            chunks = list(telegram_chunks(text))
        for chunk in chunks:
            if not reserve(chat_id):
                return None
            payload={"chat_id":chat_id,"text":chunk}
            if reply_markup:payload['reply_markup']=reply_markup
            if str(chat_id) == GROUP_ID and _OWNER_MSG_ID.get():
                payload['reply_parameters']={'message_id':_OWNER_MSG_ID.get(),'allow_sending_without_reply':True}
            response=await client.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage",json=payload)
            if response.status_code!=200 or response.json().get('ok') is not True:
                raise RuntimeError("Telegram mesajı gönderilemedi")


async def tg_edit_model_menu(chat_id, message_id, text, reply_markup):
    if str(chat_id) != "5080185444":
        raise ValueError("Model menu destination refused")
    async with httpx.AsyncClient(timeout=20) as client:
        response=await client.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/editMessageText",json={"chat_id":chat_id,"message_id":message_id,"text":text,"reply_markup":reply_markup})
        body=response.json()
        if response.status_code==400 and body.get("description", "").startswith("Bad Request: message is not modified"):
            return
        if response.status_code!=200 or body.get("ok") is not True:
            raise RuntimeError("Model menusu guncellenemedi")


async def tg_answer_callback(callback_query_id: str, text: str = ""):
    if not settings.telegram_bot_token:
        return
    async with httpx.AsyncClient(timeout=20) as client:
        await client.post(f"https://api.telegram.org/bot{settings.telegram_bot_token}/answerCallbackQuery", json={"callback_query_id": callback_query_id, "text": text})


def _find_user_by_telegram(db: Session, tg_user_id: str | None, chat_id: str | None) -> User | None:
    if tg_user_id:
        u = db.execute(select(User).where(User.telegram_user_id == str(tg_user_id))).scalar_one_or_none()
        if u:
            return u
    if chat_id:
        u = db.execute(select(User).where(User.telegram_chat_id == str(chat_id))).scalar_one_or_none()
        if u:
            return u
    return None


def _ensure_preference(db: Session, user: User):
    if not user.preferences:
        pref = Preference(user_id=user.id, data={}, connections_paused=False)
        db.add(pref)
        db.commit()
        db.refresh(user)


def _confirmation_keyboard(action_id: str):
    return {
        "inline_keyboard": [[
            {"text": "Confirm", "callback_data": f"confirm:{action_id}"},
            {"text": "Cancel", "callback_data": f"cancel:{action_id}"},
        ]]
    }


async def execute_confirmed_action(db: Session, action: AgentAction):
    payload = action.payload or {}
    if action.action_type == "mail_send":
        res = await T.mail_send_execute(db, action.user_id, payload.get("to", ""), payload.get("subject", ""), payload.get("body_text", ""))
        return res
    if action.action_type == "slack_post":
        res = T.slack_post_execute(db, action.user_id, payload.get("channel", ""), payload.get("text", ""))
        return res
    if action.action_type == "browser_task":
        res = await T.browser_task(db, action.user_id, payload.get("goal", ""), payload.get("session_id"), payload.get("vault_handles", []))
        return res
    if action.action_type == "vault_card_use":
        # placeholder execution record: actual spend flow would be browser/connector-specific
        return {"ok": True, "note": "Card use confirmed; use browser_task or specific connector flow with handle."}
    return {"error": "unknown_action_type"}


def extract_tool_call(value: str):
    decoder = json.JSONDecoder()
    for offset, char in enumerate(value):
        if char != "{":
            continue
        try:
            parsed, end = decoder.raw_decode(value, offset)
        except ValueError:
            continue
        remainder = value[end:].strip()
        if remainder not in ("", "```"):
            continue
        if not isinstance(parsed, dict) or set(parsed) - {"tool", "args"}:
            continue
        if not isinstance(parsed.get("tool"), str):
            continue
        if not isinstance(parsed.get("args", {}), dict):
            continue
        return parsed
    return None


def format_tool_reply(tool, args, reply):
    try:
        payload = json.loads(reply)
    except (ValueError, TypeError):
        return reply
    if tool == "remember_preference" and isinstance(payload, dict) and payload.get("ok"):
        if args.get("key") == "language":
            return "Tamam, daima Türkçe konuşacağım. Dil tercihini kalıcı olarak kaydettim."
        return "Tamam, tercihini kalıcı olarak kaydettim."
    labels = {"ok":"Durum", "status":"Durum", "error":"Hata", "message":"Bilgi", "count":"Sayı", "items":"Kayıtlar", "messages":"Mesajlar", "subject":"Konu", "from":"Gönderen", "body":"İçerik", "text":"Metin", "name":"Ad", "title":"Başlık", "result":"Sonuç", "key":"Tercih"}
    def readable(value):
        if value is True: return "tamamlandı"
        if value is False: return "tamamlanmadı"
        if value is None: return "yok"
        if isinstance(value, dict):
            return "; ".join(labels.get(k,k.replace("_"," ")) + ": " + readable(v) for k,v in value.items())
        if isinstance(value, list):
            return "\n".join("• " + readable(v) for v in value) if value else "Kayıt yok."
        return str(value)
    return readable(payload)


def explicit_software_build(text):
    import re, unicodedata
    v = unicodedata.normalize("NFKD", text.casefold())
    v = "".join(c for c in v if not unicodedata.combining(c)).replace("ı", "i")
    if re.search(r"\b(nasil|nedir|acikla|anlat|yapma|olusturma|gelistirme)\b", v): return False
    software = re.search(r"\b(uygulama\w*|hesap makinesi|calculator|todo|web sitesi|website|app|html|yazilim\w*)\b", v)
    command = re.search(r"\b(yap|olustur|gelistir|hazirla|kodla|build|create|make)\b", v)
    return bool(software and command)

async def _legacy_llm_reply(user: User, text: str, db: Session) -> tuple[str, dict | None]:
    """Return (reply_text, pending_action_spec or None). Uses OpenAI-compatible chat if configured, else rule-based fallback."""
    if explicit_software_build(text):
        return await dispatch_tool(user, db, "hermes_task", {"goal": text}, original_text=text)
    system = load_root_prompt()
    system += "\nKalıcı dil kuralı: Kullanıcıya her zaman Türkçe cevap ver. /restart sonrasında da Türkçe kalır. Araç çağrısı gerekiyorsa yalnızca tool ve args içeren JSON üret; kullanıcıya ham JSON veya araç iç söz dizimi gösterme. Başarı iddiasını yalnız gerçek araç sonucuna dayandır."
    _ensure_preference(db, user)
    if (user.preferences.data or {}).get("language") != "tr":
        T.remember_preference(db, user.id, "language", "tr")
    # Very small heuristic tool routing fallback when no LLM key
    if not settings.openai_api_key:
        lower = text.lower().strip()
        if lower in ("hi", "hello", "hey", "/start"):
            return ("Hi. I’m Basic Instinct. I can help with your mail, calendar, connectors, and tasks. Link your account on the web workspace if needed.", None)
        if "vault" in lower and "list" in lower:
            res = T.tool_vault_list(db, user.id)
            n = len(res.get("items", []))
            return (f"Vault items: {n}. Open Vault in the workspace to view sections (no secrets shown).", None)
        if "inbox" in lower or "mail" in lower:
            res = T.mail_inbox(db, user.id, limit=5)
            msgs = res.get("messages", [])
            if not msgs:
                return ("No mail messages stored.", None)
            lines = [f"- {m.get('subject','(no subject)')} (from {m.get('from','')})" for m in msgs[:5]]
            return ("Recent mail:\n" + "\n".join(lines), None)
        if lower.startswith("send mail") or "send email" in lower:
            # ask for structured info; safer than guessing
            return ("To send mail, please specify: recipient, subject, and body. I’ll ask you to confirm before sending.", None)
        if "calendar" in lower:
            res = T.calendar_upcoming(db, user.id)
            if res.get("error") == "missing_env":
                return (f"Google Workspace not configured. Missing env: {', '.join(res.get('missing', []))}", None)
            if res.get("error") == "not_connected":
                return ("Google Workspace is not connected. Connect it in the workspace.", None)
            events = res.get("events", [])
            if not events:
                return ("No upcoming events found.", None)
            lines = [f"- {e.get('summary','(no title)')} ({e.get('start')})" for e in events[:5]]
            return ("Upcoming events:\n" + "\n".join(lines), None)
        return ("I can help with vault, mail, calendar/drive (Google), Outlook, Linear, Notion, GitHub, Slack, Granola, and browser tasks. Tell me what you need.", None)

    # LLM path with tool descriptions (simple JSON tool protocol)
    tool_desc = """
Available tools (respond with a JSON object ONLY when calling tools):
Hermes anonymous free web tools (never use paid fallback):
For current weather, exchange rates, news or other changing facts, ALWAYS call web_search first. Include the requested place and date in the query. Do not answer changing facts from memory. Use web_extract for a URL the user asks to read. These tools do not create software jobs.
{"tool":"web_search","args":{"query":"...","limit":4}}
{"tool":"web_extract","args":{"urls":["https://..."]}}
{"tool":"vault_list","args":{"section":"logins|cards|personal|agent|optional"}}
{"tool":"gmail_search","args":{"q":"..."}}
{"tool":"gmail_get","args":{"id":"..."}}
{"tool":"calendar_upcoming","args":{}}
{"tool":"drive_search","args":{"q":"..."}}
{"tool":"outlook_search","args":{"q":"..."}}
{"tool":"linear_search","args":{"q":"..."}}
{"tool":"linear_create_issue","args":{"title":"...","team_id":"...","description":"..."}}
{"tool":"notion_search","args":{"q":"..."}}
{"tool":"github_search","args":{"q":"...","kind":"repositories|issues|code"}}
{"tool":"github_get_file","args":{"repo":"owner/name","path":"...","ref":"optional"}}
{"tool":"slack_search","args":{"q":"..."}}
{"tool":"slack_post","args":{"channel":"...","text":"..."}}  (requires confirmation)
{"tool":"granola_list_notes","args":{}}
{"tool":"mail_inbox","args":{"limit":20}}
{"tool":"mail_read","args":{"message_id":"..."}}
{"tool":"mail_send","args":{"to":"...","subject":"...","body_text":"..."}} (requires confirmation)
{"tool":"browser_task","args":{"goal":"...","vault_handles":["..."]}} (may require confirmation if spend/checkout-like)
{"tool":"a2a_send","args":{"to_user_id":"...","text":"..."}} (only if trusted+active)
{"tool":"remember_preference","args":{"key":"...","value":{}}}
{"tool":"draft_reply","args":{"context":"...","intent":"..."}}
{"tool":"hermes_task","args":{"goal":"..."}}  (runs a real task on this machine via the Hermes coding agent: builds apps, writes and runs code; takes minutes; use for kur/build/yap/uygulama requests)
If no tool is needed, respond in plain text.
Sensitive actions needing confirmation: mail_send, slack_post, spend-like vault card use, browser checkout-ish tasks.
"""
    messages = [
        {"role": "system", "content": system + "\n\nCurrent UTC time: " + W._stamp() + " (user timezone Europe/Istanbul).\n\n" + tool_desc},
        {"role": "user", "content": text},
    ]
    try:
        async with httpx.AsyncClient(timeout=40) as client:
            r = await client.post(
                f"{settings.openai_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {settings.openai_api_key}", "Content-Type": "application/json"},
                json={"model": settings.openai_model, "messages": messages, "temperature": 0.2},
            )
            if r.status_code >= 300:
                return (f"LLM request failed ({r.status_code}). I can still try simple actions if you ask plainly.", None)
            data = r.json()
            content = (((data.get("choices") or [{}])[0]).get("message") or {}).get("content") or ""
    except Exception:
        return ("I couldn't reach the model right now. Please try again.", None)

    # detect tool call JSON
    parsed_call = extract_tool_call(content)
    if parsed_call is not None:
        reply, pending = await dispatch_tool(user, db, parsed_call["tool"], parsed_call.get("args", {}), original_text=text)
        return format_tool_reply(parsed_call["tool"], parsed_call.get("args", {}), reply), pending
    return (content[:3000], None)


async def llm_reply(user: User, text: str, db: Session) -> tuple[str, dict | None]:
    if explicit_software_build(text):
        return await _legacy_llm_reply(user, text, db)
    try:
        result = await HC.request(user.id, text)
        return result['reply'], None
    except Exception:
        try:
            from .model_control import selected as selected_model
            failed_provider,failed_model=selected_model()
        except Exception:
            failed_provider,failed_model='bilinmeyen','bilinmeyen'
        return (f"{failed_provider} / {failed_model} modeline şu anda ulaşılamadı. Zaman aşımı veya sağlayıcı hatası oluştu; başka modele geçilmedi. /model ile başka model seçebilirsin.", None)


async def dispatch_tool(user: User, db: Session, tool: str, args: dict, original_text: str = ""):
    # Hermes anonymous free web, no credentials and no paid-provider fallback.
    if tool in ("web_search", "web_extract"):
        if tool == "web_search":
            result = await HW.request("web_search", {"query": args.get("query") or args.get("q", ""), "limit": args.get("limit", 4)})
        else:
            result = await HW.request("web_extract", {"urls": args.get("urls") or args.get("url") or []})
        return ((result.get("fallback_notice", "") + "\n\n" if result.get("fallback_notice") else "") + await W.answer(original_text, result, settings), None)
    # confirm-gated tools
    if tool == "mail_send":
        action = AgentAction(user_id=user.id, chat_id=user.telegram_chat_id, action_type="mail_send", payload={"to": args.get("to",""), "subject": args.get("subject",""), "body_text": args.get("body_text","")}, status="pending")
        db.add(action); db.commit(); db.refresh(action)
        return (f"Confirm send mail to {args.get('to','')}?\nSubject: {args.get('subject','')}", {"action_id": action.id})
    if tool == "slack_post":
        action = AgentAction(user_id=user.id, chat_id=user.telegram_chat_id, action_type="slack_post", payload={"channel": args.get("channel",""), "text": args.get("text","")}, status="pending")
        db.add(action); db.commit(); db.refresh(action)
        return (f"Confirm Slack post to {args.get('channel','')}?", {"action_id": action.id})
    if tool == "browser_task":
        goal = args.get("goal","")
        spendy = any(w in goal.lower() for w in ["checkout", "purchase", "buy", "pay", "payment", "order", "submit payment"])
        if spendy:
            action = AgentAction(user_id=user.id, chat_id=user.telegram_chat_id, action_type="browser_task", payload={"goal": goal, "session_id": args.get("session_id"), "vault_handles": args.get("vault_handles", [])}, status="pending")
            db.add(action); db.commit(); db.refresh(action)
            return (f"Confirm browser task (may involve spend/checkout)?\nGoal: {goal[:300]}", {"action_id": action.id})
        res = await T.browser_task(db, user.id, goal, args.get("session_id"), args.get("vault_handles", []))
        return (f"Browser task started. Job: {res.get('job_id')} (status {res.get('status')}).", None)

    # read/other tools
    try:
        if tool == "vault_list":
            res = T.tool_vault_list(db, user.id, args.get("section")); return (json.dumps(res)[:3000], None)
        if tool == "gmail_search":
            return (json.dumps(T.gmail_search(db, user.id, args.get("q","")))[:3000], None)
        if tool == "gmail_get":
            return (json.dumps(T.gmail_get(db, user.id, args.get("id","")))[:3000], None)
        if tool == "calendar_upcoming":
            return (json.dumps(T.calendar_upcoming(db, user.id))[:3000], None)
        if tool == "drive_search":
            return (json.dumps(T.drive_search(db, user.id, args.get("q","")))[:3000], None)
        if tool == "outlook_search":
            return (json.dumps(T.outlook_search(db, user.id, args.get("q","")))[:3000], None)
        if tool == "linear_search":
            return (json.dumps(T.linear_search(db, user.id, args.get("q","")))[:3000], None)
        if tool == "linear_create_issue":
            return (json.dumps(T.linear_create_issue(db, user.id, args.get("title",""), args.get("team_id",""), args.get("description","")))[:3000], None)
        if tool == "notion_search":
            return (json.dumps(T.notion_search(db, user.id, args.get("q","")))[:3000], None)
        if tool == "github_search":
            return (json.dumps(T.github_search(db, user.id, args.get("q",""), args.get("kind","repositories")))[:3000], None)
        if tool == "github_get_file":
            return (json.dumps(T.github_get_file(db, user.id, args.get("repo",""), args.get("path",""), args.get("ref")))[:3000], None)
        if tool == "slack_search":
            return (json.dumps(T.slack_search(db, user.id, args.get("q","")))[:3000], None)
        if tool == "granola_list_notes":
            return (json.dumps(T.granola_list_notes(db, user.id))[:3000], None)
        if tool == "mail_inbox":
            return (json.dumps(T.mail_inbox(db, user.id, int(args.get("limit",20))))[:3000], None)
        if tool == "mail_read":
            return (json.dumps(T.mail_read(db, user.id, args.get("message_id","")))[:3000], None)
        if tool == "a2a_send":
            res = await T.a2a_send(db, user.id, args.get("to_user_id",""), args.get("text",""))
            return (json.dumps(res)[:1500], None)
        if tool == "remember_preference":
            return (json.dumps(T.remember_preference(db, user.id, args.get("key",""), args.get("value")))[:1500], None)
        if tool == "draft_reply":
            return (json.dumps(T.draft_reply(args.get("context",""), args.get("intent","")))[:2000], None)
    except Exception as e:
        return (f"Tool error: {e}", None)
    if tool == "hermes_task":
        from .hermes_delivery import format_result
        res = await T.hermes_task(db, user.id, args.get("goal",""))
        return (format_result(res), None)
    return ("Unknown tool.", None)


async def handle_telegram_update(update: dict, db: Session):
    # Never let group callbacks authorize owner actions.
    cbmsg = (update.get("callback_query") or {}).get("message") or {}
    if str((cbmsg.get("chat") or {}).get("id", "")).startswith("-"):
        return {"handled": "group_callback_ignored"}
    # handle callback queries (confirm/cancel)
    if "callback_query" in update:
        cq = update["callback_query"]
        data = cq.get("data", "")
        cbid = cq.get("id")
        from_user = cq.get("from") or {}
        chat = (cq.get("message") or {}).get("chat") or {}
        user = _find_user_by_telegram(db, str(from_user.get("id")), str(chat.get("id")))
        if not user:
            await tg_answer_callback(cbid, "Not linked.")
            return {"handled": "callback_unlinked"}
        if data.startswith("mdl:"):
            # Inline controls are private, owner-only and never run model text.
            if str(from_user.get("id"))!="5080185444" or from_user.get("is_bot") is True or str(chat.get("id"))!="5080185444":
                return {"handled":"model_callback_ignored"}
            if str(user.telegram_user_id)!="5080185444" or user.phone!="+905432034702":
                return {"handled":"model_callback_ignored"}
            from .model_control import callback as model_callback
            try:
                model_text,keyboard=model_callback(data)
            except (ValueError,TypeError,OverflowError):
                await tg_answer_callback(cbid,"Geçersiz model düğmesi")
                return {"handled":"model_callback_ignored"}
            await tg_edit_model_menu(chat.get("id"),cq["message"]["message_id"],model_text,keyboard)
            await tg_answer_callback(cbid,"Kaydedildi" if data.startswith("mdl:s:") else "")
            return {"handled":"model_callback"}
        if data.startswith("confirm:"):
            aid = data.split(":", 1)[1]
            action = db.get(AgentAction, aid)
            if not action or action.user_id != user.id:
                await tg_answer_callback(cbid, "Not found")
                return {"handled": "callback_not_found"}
            action.status = "confirmed"
            db.commit()
            res = await execute_confirmed_action(db, action)
            action.status = "executed" if not (isinstance(res, dict) and res.get("error")) else "failed"
            action.result = res if isinstance(res, dict) else {"result": str(res)}
            db.commit()
            await tg_answer_callback(cbid, "Confirmed")
            await tg_send_message(chat.get("id"), f"Action completed: {json.dumps(action.result)[:1500]}")
            return {"handled": "callback_confirmed", "action_id": aid}
        if data.startswith("cancel:"):
            aid = data.split(":", 1)[1]
            action = db.get(AgentAction, aid)
            if action and action.user_id == user.id:
                action.status = "cancelled"
                db.commit()
            await tg_answer_callback(cbid, "Cancelled")
            await tg_send_message(chat.get("id"), "Cancelled.")
            return {"handled": "callback_cancelled", "action_id": aid}
        await tg_answer_callback(cbid, "Unknown action")
        return {"handled": "callback_unknown"}

    msg = update.get("message") or update.get("edited_message")
    if not msg:
        return {"handled": "no_message"}
    # Model commands never enter any model or peer-bot route.
    import re
    raw_model_text = (msg.get("text") or "").strip()
    raw_model_text = re.sub(r"^@instinctbig_bot\s+", "", raw_model_text, flags=re.I)
    model_match = re.fullmatch(r"/model(?:@instinctbig_bot)?(?:\s+(.*))?", raw_model_text, flags=re.I|re.S)
    from .group_guard import route, GROUP_ID
    if model_match:
        sender = msg.get("from") or {}
        if str(sender.get("id")) != "5080185444" or sender.get("is_bot") is True:
            return {"handled":"model_ignored"}
        model_route = route(msg)
        if model_route not in ("owner", "private"):
            return {"handled":"model_ignored"}
        owner = db.execute(select(User).where(User.phone == "+905432034702", User.telegram_user_id == "5080185444")).scalar_one_or_none()
        if owner is None:
            return {"handled":"model_ignored"}
        from .model_control import command as model_command, menu as model_menu
        model_keyboard=None
        try:
            model_args=(model_match.group(1) or "").strip()
            if not model_args:
                model_reply,model_keyboard=model_menu()
            else:
                model_reply=model_command(model_args)
        except Exception:
            model_reply = "Model ayarı okunamadı. Seçim değiştirilmedi."
        await tg_send_message("5080185444", model_reply,reply_markup=model_keyboard)
        return {"handled":"model_private"}
    group_route = route(msg)
    if group_route == "ignore":
        return {"handled": "group_ignored"}
    if group_route == "peer":
        from . import hermes_group as HG
        try:
            result = await HG.request("peer-group", msg.get("text") or "")
            reply = result["reply"]
        except Exception:
            reply = "Şu anda ücretsiz araştırma yanıtını hazırlayamadım."
        await tg_send_message(GROUP_ID, reply)
        return {"handled": "group_peer"}
    if group_route == "owner":
        _OWNER_MSG_ID.set(msg.get("message_id"))
        from .group_guard import directed_bot_payload, reserve_directed_hop
        from .group_guard import render_relay_payload
        directed = directed_bot_payload(msg.get("text") or "")
        if directed is None:
            relay = render_relay_payload(msg.get("text") or "")
            if relay is not None:
                import re as _re
                targets = ["Hermes_render_bot"]
                if _re.search(r"(?<![\w@])@Hermes1_instinct1_bot(?![A-Za-z0-9_])", msg.get("text") or "", _re.I):
                    targets.insert(0, "Hermes1_instinct1_bot")
                if not relay:
                    return {"handled": "render_relay_limited"}
                sentence = None
                try:
                    from . import hermes_group as _HG
                    from .group_guard import validate_relay
                    sentence, why = validate_relay(await _HG.rewrite(relay), relay)
                except Exception:
                    why = "model_error"
                if not sentence:
                    import logging as _lg
                    _lg.getLogger("telegram_group_guard").info("relay_rejected reason=%s", why)
                    return {"handled": "render_relay_rejected"}
                sent = 0
                for target in targets:
                    if not reserve_directed_hop():
                        break
                    await tg_send_message(GROUP_ID, "@" + target + " " + sentence, owner_target=target, relay_only=True)
                    sent += 1
                if not sent:
                    return {"handled": "render_relay_limited"}
                return {"handled": "render_relay"}
        if directed is not None:
            target, literal = directed
            if not reserve_directed_hop():
                return {"handled": "hermes1_directed_limited"}
            await tg_send_message(GROUP_ID, literal, owner_target=target)
            return {"handled": "hermes1_directed" if target == "Hermes1_instinct1_bot" else "hermes_render_directed"}
    chat = msg.get("chat") or {}
    from_user = msg.get("from") or {}
    chat_id = str(chat.get("id"))
    tg_user_id = str(from_user.get("id")) if from_user.get("id") is not None else None
    text = (msg.get("text") or "").strip()
    # Owner-only diagnostic: never reply into a group or update its linkage.
    command = text.split(maxsplit=1)[0].casefold() if text else ""
    if command in ("/chatid", "/chatid@instinctbig_bot"):
        if tg_user_id != "5080185444" or from_user.get("is_bot") is True:
            return {"handled": "chatid_ignored"}
        owner = db.execute(select(User).where(
            User.phone == "+905432034702",
            User.telegram_user_id == tg_user_id,
        )).scalar_one_or_none()
        if owner is None or not chat_id.lstrip("-").isdigit():
            return {"handled": "chatid_ignored"}
        await tg_send_message(tg_user_id, f"chat id: {chat_id}")
        return {"handled": "chatid_private"}
    if text.casefold() == "/restart":
        linked = _find_user_by_telegram(db, tg_user_id, chat_id)
        if linked:
            T.remember_preference(db, linked.id, "language", "tr")
            await tg_send_message(chat_id, "Hazırım. Türkçe devam ediyorum; kalıcı tercihlerin korunuyor.")
        else:
            await tg_send_message(chat_id, "Bu sohbet henüz hesabına bağlı değil. Web panelindeki bağlantı koduyla hesabını bağlayabilirsin.")
        return {"handled": "restart"}

    # /start <code> linking flow
    if text.startswith("/start"):
        parts = text.split(maxsplit=1)
        if len(parts) == 2:
            code = parts[1].strip()
            rec = db.execute(select(TelegramLinkCode).where(TelegramLinkCode.code == code, TelegramLinkCode.consumed == False)).scalar_one_or_none()  # noqa: E712
            if rec:
                user = db.get(User, rec.user_id)
                if user:
                    user.telegram_user_id = tg_user_id
                    user.telegram_chat_id = chat_id
                    if from_user.get("username"):
                        user.telegram_username = from_user.get("username")
                    rec.consumed = True
                    _ensure_preference(db, user)
                    db.commit()
                    await tg_send_message(chat_id, 'Telegram hesabınız Basic Instinct hesabınıza bağlandı. Türkçe devam ediyorum.')
                    return {"handled": "linked"}
        # normal start
        user = _find_user_by_telegram(db, tg_user_id, chat_id)
        if user:
            await tg_send_message(chat_id, 'Merhaba, ben Basic Instinct. Nasıl yardımcı olayım?')
        else:
            await tg_send_message(chat_id, 'Sohbeti bağlamak için panelde İletişim sayfasından kod oluşturup /start kod gönderin.')
        return {"handled": "start"}

    user = _find_user_by_telegram(db, tg_user_id, chat_id)
    if not user:
        await tg_send_message(chat_id, "This chat isn’t linked. Open the workspace Contact page, generate a Telegram link code, and send /start <code>.")
        return {"handled": "unlinked"}

    # update chat linkage if changed
    if group_route == "private" and user.telegram_chat_id != chat_id:
        user.telegram_chat_id = chat_id
        db.commit()

    voice_origin = bool(not text and (msg.get("voice") or msg.get("audio")))
    if voice_origin:
        from . import telegram_voice as V
        heard = await V.transcribe(settings.telegram_bot_token, msg)
        if not heard:
            await tg_send_message(chat_id, "Ses çözülemedi, sesli mesajı yazıya çeviremedim. Lütfen yazarak dene.")
            return {"handled": "voice_failed"}
        text = heard
        await tg_send_message(chat_id, "🎤 Anladığım: " + heard[:500])
    reply, pending = await llm_reply(user, text, db)
    if voice_origin and V.eligible(reply, pending):
        mp3 = await V.tts(reply)
        if mp3 and await V.send_voice(settings.telegram_bot_token, chat_id, mp3, msg.get("message_id")):
            return {"handled": "voice_message", "pending": False}
    if pending and pending.get("action_id"):
        await tg_send_message(chat_id, reply, reply_markup=_confirmation_keyboard(pending["action_id"]))
    else:
        await tg_send_message(chat_id, reply[:4000] if reply else "(no response)")
    return {"handled": "message", "pending": bool(pending)}
