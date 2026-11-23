"""Test-group routing and owner relay. Bot text never enters the private root agent."""
import hashlib
import re
import sqlite3
import threading
import time
from datetime import datetime
from zoneinfo import ZoneInfo

CHAT_ID = -1002498879871
OWNER_ID = '5080185444'
SELF = 'instinctbasic_bot'
TARGETS = {'instinctbig_bot', 'hermes1_instinct1_bot', 'hermes_render_bot'}
BOTS = TARGETS | {SELF}
STARTED = time.time()
LOCK = threading.RLock()
DB_PATH = '/tmp/basic-bot-claims.sqlite'
HANDLE = re.compile(r'@([a-z0-9_]+)', re.I)
ENDING = re.compile(r'(?i)\s+(?:der\s*misin|de|s[oö]yler\s*misin|s[oö]yle|sorar\s*m[ıi]s[ıi]n|sor)\s*[?.!]*$')


def first_bot(text):
    for m in HANDLE.finditer(text or ''):
        h = m.group(1).lower()
        while h not in BOTS and h.endswith('_bot_bot'):
            h = h[:-4]
        if h in BOTS:
            return h
    return None


def in_test(message):
    return (message.get('chat') or {}).get('id') == CHAT_ID


def first_is_self(message):
    return first_bot(message.get('text') or '') == SELF


def claim(key):
    with LOCK, sqlite3.connect(DB_PATH) as c:
        c.execute('CREATE TABLE IF NOT EXISTS claims (key TEXT PRIMARY KEY, stamp REAL)')
        c.execute('DELETE FROM claims WHERE stamp < ?', (time.time()-86400,))
        try:
            c.execute('INSERT INTO claims VALUES (?,?)', (str(key),time.time()))
        except sqlite3.IntegrityError:
            return False
    return True


def istanbul_now():
    return datetime.now(ZoneInfo('Europe/Istanbul'))


def clock_answer(text):
    text=HANDLE.sub('', text or '').strip().casefold()
    if re.fullmatch(r'(?:şu an |su an |şimdi |simdi )?(?:saat kaç|saat kac|saat kaçtır|saat kactir|tarih ne|bugünün tarihi ne|bugunun tarihi ne)[?.!\s]*',text):
        return istanbul_now().strftime('İstanbul saati %H:%M, tarih %d.%m.%Y.')
    return ''


def relay_plan(message):
    frm=message.get('from') or {}
    if (not in_test(message) or str(frm.get('id')) != OWNER_ID or frm.get('is_bot')
            or message.get('edit_date') or not first_is_self(message)):
        return None
    stamp=message.get('date') or 0
    if stamp < int(STARTED) or not 0 <= time.time()-stamp <= 120:
        return None
    text=message.get('text') or ''
    handles=[m.group(1).lower() for m in HANDLE.finditer(text)]
    if not handles or handles[0]!=SELF or any(h not in BOTS for h in handles):
        return None
    targets=list(dict.fromkeys(h for h in handles[1:] if h in TARGETS))
    if not targets or not ENDING.search(text):
        return None
    if any(e.get('type') in {'code','pre','url','text_link'} for e in message.get('entities',[])):
        return None
    prefix=re.match(r"(?i)^\s*@instinctbasic_bot\b\s*((?:(?:@(?:instinctbig_bot|hermes1_instinct1_bot|hermes_render_bot)\b(?:['’](?:ya|ye|a|e)|\s+(?:ya|ye|a|e)\b)?|ve\b|ile\b)[\s,]*)+)",text)
    if not prefix:
        return None
    body=ENDING.sub('', ' '+text[prefix.end():]).strip()
    if not body or '@' in body or len(body)>1000:
        return None
    return targets,body


def handle_owner_relay(message, send_fn):
    plan=relay_plan(message)
    if plan is None:
        return False
    from .bot_group import reserve, record_send
    from ..relay_model_rewrite import rewrite_request
    targets,body=plan
    for target in targets:
        if not claim('owner:%s:%s' % (message.get('message_id'),target)):
            continue
        if not reserve(message, 'relay:'+target+':'+body, bot=False):
            continue
        rewritten=rewrite_request(body)
        if not rewritten:
            send_fn(CHAT_ID,'İstek hazırlanamadı. Model gecikmiş veya yanıt denetimden geçmemiş olabilir.',message.get('message_id'))
            continue
        receipt=send_fn(CHAT_ID,'@'+target+' '+rewritten,message.get('message_id'))
        record_send(receipt,message,hop=1)
    return True
