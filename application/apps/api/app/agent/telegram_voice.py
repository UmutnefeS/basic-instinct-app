"""Bounded Turkish voice input and Sulafat output. Never log keys or audio."""
import asyncio,base64,io,logging,os,re,wave
import httpx
log=logging.getLogger('telegram_voice')
MAX_BYTES=20*1024*1024
async def transcribe(token,message):
    media=message.get('voice') or message.get('audio') or {}
    key=os.environ.get('GROQ_API_KEY','')
    if not key or not token or not media.get('file_id') or media.get('file_size',0)>MAX_BYTES or media.get('duration',0)>600:return None
    try:
        async with httpx.AsyncClient(timeout=60,follow_redirects=False) as c:
            r=await c.post(f'https://api.telegram.org/bot{token}/getFile',json={'file_id':media['file_id']});r.raise_for_status()
            data=r.json();path=(data.get('result') or {}).get('file_path','')
            if not data.get('ok') or not path or '..' in path or '://' in path:return None
            name=path.rsplit('/',1)[-1]
            if name.endswith('.oga'):name=name[:-4]+'.ogg'
            audio=bytearray()
            async with c.stream('GET',f'https://api.telegram.org/file/bot{token}/{path}') as stream:
                stream.raise_for_status()
                async for chunk in stream.aiter_bytes():
                    audio.extend(chunk)
                    if len(audio)>MAX_BYTES:return None
            r=await c.post('https://api.groq.com/openai/v1/audio/transcriptions',headers={'Authorization':'Bearer '+key},data={'model':'whisper-large-v3-turbo','language':'tr','response_format':'json'},files={'file':(name,bytes(audio),media.get('mime_type') or 'audio/ogg')});r.raise_for_status()
            text=(r.json().get('text') or '').strip()
        log.info('voice_transcribed chars=%s',len(text));return text or None
    except Exception as e:log.warning('voice_transcribe_failed type=%s',type(e).__name__);return None

def eligible(text,pending=None):
    if not text or len(text)>1000 or pending:return False
    if re.search(r'data:image|!\[|https?://\S+\.(?:png|jpe?g|gif|webp)|\b(?:hata|error|başarısız|başaramadım|hazırlayamadım|ulaşamadım|yanıt alınamadı)\b',text,re.I):return False
    return True

def _encode(raw):
    import lameenc
    if raw[:4]==b'RIFF':
        with wave.open(io.BytesIO(raw),'rb') as w:
            if w.getsampwidth()!=2:raise ValueError('Unsupported PCM')
            pcm,rate,ch=w.readframes(w.getnframes()),w.getframerate(),w.getnchannels()
    else:pcm,rate,ch=raw,24000,1
    enc=lameenc.Encoder();enc.set_bit_rate(48);enc.set_in_sample_rate(rate);enc.set_channels(ch);enc.set_quality(2)
    return bytes(enc.encode(pcm)+enc.flush())

async def tts(text):
    key=os.environ.get('GEMINI_API_KEY','')
    spoken=re.sub(r'https?://\S+','',text or '');spoken=re.sub(r'[*_`#>]+','',spoken).strip()
    if not key or not spoken or len(spoken)>1000:return None
    body={'contents':[{'parts':[{'text':spoken}]}],'generationConfig':{'responseModalities':['AUDIO'],'speechConfig':{'voiceConfig':{'prebuiltVoiceConfig':{'voiceName':'Sulafat'}}}}}
    try:
        async with httpx.AsyncClient(timeout=60) as c:
            data=None
            for model in ('gemini-3.8-flash-tts','gemini-2.5-flash-preview-tts'):
                r=await c.post('https://generativelanguage.googleapis.com/v1beta/models/'+model+':generateContent',headers={'x-goog-api-key':key},json=body)
                if r.status_code<300:data=r.json();break
                if r.status_code in (401,403,429):break
            if not data:return None
        parts=data['candidates'][0]['content']['parts'];inline=next(p['inlineData'] for p in parts if 'inlineData' in p)
        raw=base64.b64decode(inline['data']);mp3=await asyncio.to_thread(_encode,raw)
        log.info('voice_tts_ok bytes=%s',len(mp3));return mp3 if len(mp3)>1000 else None
    except Exception as e:log.warning('voice_tts_failed type=%s',type(e).__name__);return None

async def send_voice(token,chat_id,mp3,message_id=None):
    try:
        from .group_guard import reserve
        if not reserve(chat_id):return False
        payload={'chat_id':str(chat_id)}
        if message_id:payload['reply_to_message_id']=str(message_id)
        async with httpx.AsyncClient(timeout=60) as c:
            r=await c.post(f'https://api.telegram.org/bot{token}/sendVoice',data=payload,files={'voice':('cevap.mp3',bytes(mp3),'audio/mpeg')})
            ok=r.status_code==200 and r.json().get('ok') is True
        log.info('voice_send_ok=%s',ok);return ok
    except Exception as e:log.warning('voice_send_failed type=%s',type(e).__name__);return False
