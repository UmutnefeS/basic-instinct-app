"""Scoped owner/peer group routing. No authority comes from peer messages."""
import re,sqlite3,time,os,logging
log=logging.getLogger("telegram_group_guard")
def rejected(reason):
 log.info("group_rejected reason=%s",reason)
 return "ignore"
GROUP_ID='-1002498879871';OWNER_ID='5080185444'
BOTS={'8846663827':'hermes1_instinct1_bot','9174335829':'hermes_render_bot','9222555897':'instinctbasic_bot'}
STATE_PATH='/app/jobs/telegram-group-guard.sqlite3'
def store():
 os.makedirs(os.path.dirname(STATE_PATH),exist_ok=True)
 db=sqlite3.connect(STATE_PATH,timeout=5)
 db.execute('CREATE TABLE IF NOT EXISTS events (at REAL NOT NULL)')
 db.execute('CREATE TABLE IF NOT EXISTS guard (id INTEGER PRIMARY KEY, quiet REAL NOT NULL, hops INTEGER NOT NULL)')
 db.execute('INSERT OR IGNORE INTO guard VALUES (1,0,0)');db.commit();return db
def route(msg,now=None):
 chat=msg.get('chat') or {};cid=str(chat.get('id',''));sender=msg.get('from') or {};uid=str(sender.get('id',''));text=msg.get('text') or ''
 group=chat.get('type') in ('group','supergroup') or cid.startswith('-')
 if not group:return 'private'
 if cid!=GROUP_ID:return rejected('wrong_group')
 if not(re.search(r'(?<![\w@])@instinctbig_bot\b',text,re.I) or re.match(r'^/[a-z0-9_]+@instinctbig_bot(?:\s|$)',text,re.I)):return rejected('not_targeted')
 names=[x.lower() for x in re.findall(r'@([A-Za-z0-9_]*bot)\b',text,re.I)]
 rto=(msg.get('reply_to_message') or {}).get('from') or {}
 if len(names)>1 and not names[0].startswith('instinctbig_bot') and str(rto.get('username','')).casefold()!='instinctbig_bot':return rejected('first_mention_other_bot')
 if uid==OWNER_ID and sender.get('is_bot') is not True:kind='owner'
 elif sender.get('is_bot') is True and uid in BOTS and str(sender.get('username','')).casefold()==BOTS[uid]:kind='peer'
 else:return rejected('sender_not_allowed')
 if kind=='peer':
  rt=str(rto.get('username','')).casefold()=='instinctbig_bot'
  starts=re.match(r'^\s*@instinctbig_bot\b',text,re.I) or re.match(r'^/[a-z0-9_]+@instinctbig_bot(?:\s|$)',text,re.I)
  if not(rt or starts):return rejected('peer_not_addressed_first')
 reply=msg.get('reply_to_message') or {};depth=0
 while reply:
  depth+=1
  if depth>=4:return rejected('reply_depth')
  reply=reply.get('reply_to_message') or {}
 now=time.time() if now is None else now
 try:
  with store() as db:
   db.execute('BEGIN IMMEDIATE');quiet,hops=db.execute('SELECT quiet,hops FROM guard WHERE id=1').fetchone()
   if quiet>now:return rejected('quiet_window')
   if kind=='owner':db.execute('UPDATE guard SET hops=0 WHERE id=1')
   elif hops>=4:return rejected('hop_limit')
   else:db.execute('UPDATE guard SET hops=hops+1 WHERE id=1')
  return kind
 except (OSError,sqlite3.Error) as exc:
  log.error('group_state_failed type=%s',type(exc).__name__)
  return rejected('state_error')
def reserve(chat_id,now=None):
 if str(chat_id)!=GROUP_ID:return True
 now=time.time() if now is None else now
 try:
  with store() as db:
   db.execute('BEGIN IMMEDIATE');quiet,hops=db.execute('SELECT quiet,hops FROM guard WHERE id=1').fetchone()
   if quiet>now:return False
   n=db.execute('SELECT COUNT(*) FROM events WHERE at>?',(now-300,)).fetchone()[0]
   if n>=20:
    db.execute('UPDATE guard SET quiet=? WHERE id=1',(now+600,));return False
   db.execute('INSERT INTO events VALUES (?)',(now,))
   if n+1>=20:db.execute('UPDATE guard SET quiet=? WHERE id=1',(now+600,))
   return True
 except (OSError,sqlite3.Error):return False
def clean(text):return str(text).replace('@','')


def hermes1_payload(text):
    # A literal owner-authored message, never generated or inferred by a model.
    text=re.sub(r'^@instinctbig_bot\s+', '', str(text).strip(), flags=re.I)
    match=re.fullmatch(r"Hermes1['’]?e\s+(.+?)\s+de[.!]?",text,flags=re.I|re.S)
    if not match:return None
    body=clean(match.group(1)).strip()
    return body if body and len(body)<=3000 else None

def reserve_directed_hop():
    try:
        with store() as db:
            db.execute('BEGIN IMMEDIATE')
            quiet,hops=db.execute('SELECT quiet,hops FROM guard WHERE id=1').fetchone()
            if quiet>time.time() or hops>=4:return False
            db.execute('UPDATE guard SET hops=hops+1 WHERE id=1')
            return True
    except (OSError,sqlite3.Error):return False


def directed_bot_payload(text):
    # Only literal owner text may start a controlled bot message.
    old=hermes1_payload(text)
    if old is not None:return ('Hermes1_instinct1_bot',old)
    text=re.sub(r'^@instinctbig_bot\s+', '', str(text).strip(), flags=re.I)
    match=re.fullmatch(r"Hermes_render['’]?e\s+(.+?)\s+de[.!]?",text,flags=re.I|re.S)
    if not match:return None
    body=clean(match.group(1)).strip()
    return ('Hermes_render_bot',body) if body and len(body)<=3000 else None


_TARGETS={'hermes1_instinct1_bot':'Hermes1_instinct1_bot','hermes_render_bot':'Hermes_render_bot'}
def natural_payload(text):
    # Owner-authored literal text only: "@Instinctbig_bot @Target'a <mesaj> [de|dermisin]".
    text=re.sub(r'^@instinctbig_bot\s+','',str(text).strip(),flags=re.I)
    m=re.match(r"@(hermes1_instinct1_bot|hermes_render_bot)(?:\s*_bot(?:['\u2019]?\s*(?:a|e|ya|ye)(?=\s))?|['\u2019](?:a|e|ya|ye))?\s+(.+)",text,flags=re.I|re.S)
    if not m:return None
    body=re.sub(r"\s+(?:de|der\s*misin|diyebilir\s*misin|dermisin)[.!?]*$","",m.group(2).strip(),flags=re.I)
    body=clean(body).strip()
    return (_TARGETS[m.group(1).lower()],body) if body and len(body)<=3000 else None


ALLOWED_BOT_MENTIONS=('Hermes1_instinct1_bot','Hermes_render_bot')
def clean_keep(text):
    # Strip '@' everywhere except the two allowed peer bots (bot-to-bot mode).
    s=re.sub(r'@(?=(?:Hermes1_instinct1_bot|Hermes_render_bot)(?![A-Za-z0-9_]))','\x00',str(text),flags=re.I)
    return s.replace('@','').replace('\x00','@')
_RECENT={}
def duplicate_mention(text):
    now=time.time()
    for k in [k for k,v in _RECENT.items() if now-v>120]:_RECENT.pop(k,None)
    if text in _RECENT:return True
    _RECENT[text]=now;return False


_MENTION=re.compile(r'@(Hermes1_instinct1_bot|Hermes_render_bot)(?![A-Za-z0-9_])',re.I)
_CANON={'hermes1_instinct1_bot':'Hermes1_instinct1_bot','hermes_render_bot':'Hermes_render_bot'}
def split_messages(text):
    """One message per allowed bot, each starting with its single @tag (first-mention rule on our own sends)."""
    s=str(text);ms=list(_MENTION.finditer(s))
    if not ms:return [s.replace('@','')]
    pre=s[:ms[0].start()]
    parts=[]
    for i,m in enumerate(ms):
        end=ms[i+1].start() if i+1<len(ms) else len(s)
        body=(pre if i==0 else '')+s[m.end():end]
        parts.append([_CANON[m.group(1).lower()],body])
    bodies=[re.sub(r'[\s,;:]+$','',re.sub(r'^[\s,;:]+','',p[1].replace('@',''))) for p in parts]
    # empty body (tags listed together): borrow the next non-empty body
    for i in range(len(parts)):
        if not bodies[i]:
            for j in list(range(i+1,len(parts)))+list(range(0,i)):
                if bodies[j]:bodies[i]=bodies[j];break
    out={}
    for (bot,_),b in zip(parts,bodies):
        if bot in out:
            if b and b not in out[bot]:out[bot]+=' '+b
        else:out[bot]=b
    return ['@%s %s'%(bot,b) if b else '@'+bot for bot,b in out.items()][:2]


_RENDER=re.compile(r'(?<![\w@])@Hermes_render_bot(?![A-Za-z0-9_])',re.I)
def render_relay_payload(text):
    """Deterministic payload for Hermes_render_bot from the literal owner message. No model."""
    s=str(text)
    if not _RENDER.search(s):return None
    s=re.sub(r"@\w+(?:\s+_bot(?![\w]))?(?:(?:['\u2019]|\s+)(?:ya|ye|a|e)(?![\w]))?",'\x00',s)
    s=re.sub(r'\x00(?:\s*(?:,|\bve\b|\bile\b)?\s*\x00)+','\x00',s,flags=re.I)
    s=re.sub(r'^\s*\x00\s*','',s)
    s=re.sub(r'\x00\s*(?:ve|ile)\b','',s,flags=re.I)
    s=s.replace('\x00',' ')
    s=re.sub(r'^\s*(?:ve|ile)\s+','',s,flags=re.I)
    s=re.sub(r"\s+(?:de|der\s*misin|dermisin|s[o\u00f6]yler?\s*misin|s[o\u00f6]yle|s[o\u00f6]yler\s*misin)\s*[.!?]*\s*$",'',s.strip(),flags=re.I)
    s=re.sub(r'\s+',' ',s).strip()
    return s if s and len(s)<=3000 else ''


_AYLAR=['Ocak','Subat','Mart','Nisan','Mayis','Haziran','Temmuz','Agustos','Eylul','Ekim','Kasim','Aralik']
_GUNLER=['Pazartesi','Sali','Carsamba','Persembe','Cuma','Cumartesi','Pazar']
def clock_line():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    n=datetime.now(ZoneInfo('Europe/Istanbul'))
    return '[Sistem saati (guvenilir): Istanbul, %d %s %d %s, saat %02d:%02d. Saat veya tarih sorulursa bunu kullan.]\n'%(n.day,_AYLAR[n.month-1],n.year,_GUNLER[n.weekday()],n.hour,n.minute)


import unicodedata
_TR=str.maketrans({'\u0131':'i','\u0130':'i','\u00f6':'o','\u00d6':'o','\u00fc':'u','\u00dc':'u','\u015f':'s','\u015e':'s','\u00e7':'c','\u00c7':'c','\u011f':'g','\u011e':'g','\u00e2':'a','\u00ee':'i','\u00fb':'u'})
def _norm(s):return unicodedata.normalize('NFC',str(s)).translate(_TR).lower()
_STOP={'bir','ve','ile','lutfen','mi','mu','misin','misiniz','soyle','soyler','soylermisin','soylermisiniz','sor','sorar','sorarmisin','sorarmisiniz','iste','ister','istermisin','de','der','dermisin','dersin','diye','a','e','ya','ye','na','ne','da','den','dan','bana','ona','sen','sizin','bunu','su','bu','o','ki','sana','sunu','hangi','kac','musun','musunuz','tan','ten'}
_NEG={'degil','hayir','yapma','etme','gonderme','silme','yok','asla','hicbir'}
def _stems(s):
    toks=re.findall(r'[a-z0-9]+',_norm(s))
    return [t for t in toks if t not in _STOP and len(t)>1],toks
def _same(a,b):
    if a[:5]==b[:5]:return True
    m=min(len(a),len(b))
    return m>=4 and (a.startswith(b) or b.startswith(a))
def validate_relay(candidate,source):
    """Narrow validator (shared design with Hermes2). Returns (sentence|None, reason). No raw fallback."""
    src=str(source or '').strip();raw=str(candidate or '').strip()
    if not 2<=len(src)<=220:return None,'source_length'
    if re.search(r'[`/\\<>{}&]|https?:|www\.|\.(?:com|net|org|io|top|sh|ru|me|app|dev)\b|@',src,re.I):return None,'source_code_or_url'
    ssteam,stoks=_stems(src)
    if _NEG & set(stoks):return None,'source_negation'
    if any(len(t)>=5 and t.endswith(('ma','me')) for t in stoks):return None,'source_ambiguous_negation'
    s=re.sub(r'\s+',' ',raw.strip('"\'`\u201c\u201d')).strip()
    if '\n' in raw or '\r' in raw:return None,'multiline'
    if not 2<=len(s)<=220:return None,'length'
    if re.search(r'[@/\\`<>{}&]|https?:|www\.|\.(?:com|net|org|io|top|sh|ru|me|app|dev)\b|&[a-z]+;',s,re.I):return None,'forbidden_chars'
    if re.search(r'[.!?]',s[:-1]):return None,'multi_sentence'
    if re.search(r'[\U0001F000-\U0001FFFF\u2600-\u27BF]',s):return None,'emoji'
    if not re.search(r'[A-Za-z\u00c0-\u024f0-9]',s):return None,'no_text'
    ostem,otoks=_stems(s)
    if _NEG & set(otoks):return None,'output_negation'
    if re.findall(r'\d+',src)!=re.findall(r'\d+',s):return None,'numbers_differ'
    from .relay_rewrite_validation import validation_reason
    why=validation_reason(src,s)
    if why:return None,'shared:'+why
    return s,'ok'
