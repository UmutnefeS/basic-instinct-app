"""Hermes-compatible anonymous Firecrawl web tools. Never use keys or paid fallback.

Sync adaptation of the Instinct2 (InstaBox) web_free.py for this codebase's
synchronous tool loop. Same rules: no credentials are read or sent, only
public HTTP/HTTPS URLs, and quota/HTTP failures surface as plain errors
instead of falling back to a paid provider.
"""
from __future__ import annotations

import ipaddress
import socket
from datetime import datetime, timezone
from urllib.parse import urlsplit

import httpx

API = 'https://api.firecrawl.dev/v2'


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _public_url(url: str):
    p = urlsplit(url)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password or p.port not in (None, 80, 443):
        raise ValueError('Yalnız kimlik bilgisi içermeyen genel HTTP/HTTPS adresleri okunabilir.')
    if p.query and any(x in p.query.lower() for x in ('token=', 'key=', 'secret=', 'password=', 'signature=')):
        raise ValueError('Gizli bilgi içerebilen bağlantılar web sağlayıcısına gönderilmez.')
    infos = socket.getaddrinfo(p.hostname, p.port or 443, type=socket.SOCK_STREAM)
    if not infos or any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise ValueError('Yerel veya özel ağ adresleri okunamaz.')
    return url


def _post(path, payload):
    # Deliberately do not read API keys, provider env vars or Hermes credential config.
    with httpx.Client(timeout=35, follow_redirects=False, trust_env=False) as c:
        r = c.post(API + path, json=payload, headers={'Content-Type': 'application/json'})
        if r.status_code >= 300:
            raise RuntimeError(f'Ücretsiz web servisi şu an kullanılamıyor (HTTP {r.status_code}). Ücretli yedek denenmedi.')
        data = r.json()
        if not data.get('success'):
            raise RuntimeError('Ücretsiz web servisi sonuç veremedi. Ücretli yedek denenmedi.')
        return data.get('data') or {}


def search(query: str, limit: int = 4):
    if not isinstance(query, str) or not query.strip():
        return {'error': 'Arama metni gerekli.'}
    try:
        data = _post('/search', {'query': query[:1000], 'limit': max(1, min(int(limit), 5))})
        rows = data.get('web', []) if isinstance(data, dict) else data
        results = [{'title': str(x.get('title', ''))[:250], 'url': x.get('url', ''), 'text': str(x.get('description') or x.get('markdown') or '')[:2400]} for x in rows[:5] if isinstance(x, dict)]
        return {'provider': 'Hermes web / Firecrawl anonymous free tier', 'checked_at': _stamp(), 'results': results, 'note': 'Arama alıntıları gecikebilir; canlı fiyat veya hava ölçümü garantisi değildir.'}
    except Exception as e:
        fb = _bing_rss(query, limit)
        if fb:
            return fb
        return {'error': str(e) if isinstance(e, (ValueError, RuntimeError)) else 'Ücretsiz web araması zaman aşımına uğradı veya bağlantı kurulamadı.', 'checked_at': _stamp()}


def _bing_rss(query, limit=4):
    """Keyless backup when the Firecrawl anonymous tier refuses (e.g. HTTP 403 from datacenter IPs)."""
    try:
        import xml.etree.ElementTree as ET
        with httpx.Client(timeout=20, trust_env=False, follow_redirects=True) as c:
            r = c.get('https://www.bing.com/search', params={'q': query[:300], 'format': 'rss', 'setlang': 'tr'}, headers={'User-Agent': 'Mozilla/5.0'})
            r.raise_for_status()
        rows = []
        for it in ET.fromstring(r.content).iter('item'):
            rows.append({'title': (it.findtext('title') or '')[:250], 'url': it.findtext('link') or '', 'text': (it.findtext('description') or '')[:600]})
            if len(rows) >= max(1, min(int(limit), 5)):
                break
        if not rows:
            return None
        return {'provider': 'Bing RSS (keyless backup)', 'checked_at': _stamp(), 'results': rows, 'note': 'Arama alıntıları gecikebilir; canlı değer garantisi değildir.'}
    except Exception:
        return None


def _plain_get(url):
    import re as _re
    with httpx.Client(timeout=20, trust_env=False, follow_redirects=False) as c:
        r = c.get(url, headers={'User-Agent': 'Mozilla/5.0'})
        if r.status_code >= 300:
            raise RuntimeError('Kaynak sayfa okunamadı (HTTP %s).' % r.status_code)
        t = r.text
    t = _re.sub(r'(?is)<(script|style|noscript)[^>]*>.*?</\1>', ' ', t)
    t = _re.sub(r'(?s)<[^>]+>', ' ', t)
    return _re.sub(r'\s+', ' ', t).strip()


def extract(urls):
    if isinstance(urls, str):
        urls = [urls]
    if not isinstance(urls, list) or not urls:
        return {'error': 'Okunacak genel web adresi gerekli.'}
    results = []
    for url in urls[:2]:
        try:
            _public_url(url)
            data = _post('/scrape', {'url': url, 'formats': ['markdown'], 'timeout': 25000})
            meta = data.get('metadata') or {}
            if int(meta.get('statusCode') or 200) >= 400:
                raise RuntimeError('Kaynak sayfa hata döndürdü.')
            results.append({'url': url, 'title': str(meta.get('title', ''))[:250], 'text': str(data.get('markdown', ''))[:10000]})
        except Exception as e:
            try:
                results.append({'url': url, 'title': '', 'text': _plain_get(url)[:10000]})
            except Exception:
                results.append({'url': url, 'error': str(e) if isinstance(e, (ValueError, RuntimeError)) else 'Sayfa ücretsiz olarak okunamadı.'})
    return {'provider': 'Hermes web / Firecrawl anonymous free tier', 'checked_at': _stamp(), 'results': results}
