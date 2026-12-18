"""Ortak hafıza istemcisi (Hindsight 1.3.3 REST).

Basic'te MCP istemcisi yok; bu yüzden doğrudan HTTP kullanılır. Bank adı
Hermes2 ile ortak: "hermes". İki işlem:

* :func:`retain`  POST /v1/default/banks/{bank}/memories   {"items": [{"content": ...}]}
* :func:`recall`  POST /v1/default/banks/{bank}/memories/recall  {"query": ...}

Adres ve anahtar Render env'inden gelir (HINDSIGHT_URL, HINDSIGHT_API_KEY);
kodda sır yok. Hata durumunda çağıran taraf "erişilemiyor" der, uydurmaz.
"""
from __future__ import annotations

import httpx

from .config import get_settings

BANK = "hermes"
TIMEOUT = 40


def _base() -> str:
    return (get_settings().hindsight_url or "").rstrip("/")


def _headers() -> dict:
    return {
        "Authorization": "Bearer " + (get_settings().hindsight_api_key or ""),
        "Content-Type": "application/json",
    }


def _post(url: str, payload: dict):
    """POST with one retry: Funnel ucu (telefon uzerinden) ara sira TLS el sikismasinda
    zaman asimina dusuyor; tek deneme kullanicayi bosuna hataya dusuruyor."""
    last = None
    for attempt in (1, 2):
        try:
            with httpx.Client(timeout=TIMEOUT) as client:
                return client.post(url, headers=_headers(), json=payload)
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as e:
            last = e
            print("[hindsight] deneme %d basarisiz %s" % (attempt, type(e).__name__), flush=True)
    raise last


def configured() -> bool:
    """Adres ve anahtar tanımlı mı (ikisi de yoksa hafıza kapalı)."""
    return bool(_base() and get_settings().hindsight_api_key)


def retain(content: str) -> bool:
    """Metni ortak hafızaya yaz. Başarıda True, her türlü hatada False."""
    text = (content or "").strip()
    if not text or not configured():
        return False
    # Hindsight'in cikarim adimi baglamsiz/kisa metni (or. tek bir kod) dusurebiliyor:
    # 19 Aralik testinde "BASIC-TEST-4421" tek basina 0 kayit uretti. Kisa metni tek
    # cumleye ceviriyoruz ki hatirlanabilsin.
    if len(text.split()) < 4:
        text = "Mustafa şunu kaydetti: " + text
    url = _base() + "/v1/default/banks/" + BANK + "/memories"
    try:
        r = _post(url, {"items": [{"content": text}], "async": False})
        ok = r.status_code < 300
        print("[hindsight] retain status=%s ok=%s chars=%d" % (r.status_code, ok, len(text)), flush=True)
        return ok
    except Exception as e:  # ag hatasi, DNS, TLS, zaman asimi
        print("[hindsight] retain failed %s: %s" % (type(e).__name__, str(e)[:150]), flush=True)
        return False


def recall(query: str, limit: int = 5) -> list[str] | None:
    """Sorguya en yakın kayıtların metinleri. Erişilemezse None, sonuç yoksa []."""
    q = (query or "").strip()
    if not q or not configured():
        return None
    url = _base() + "/v1/default/banks/" + BANK + "/memories/recall"
    try:
        r = _post(url, {"query": q})
        if r.status_code >= 300:
            print("[hindsight] recall status=%s" % r.status_code, flush=True)
            return None
        results = (r.json() or {}).get("results") or []
        texts = [str(x.get("text") or "").strip() for x in results if isinstance(x, dict)]
        texts = [t for t in texts if t][:limit]
        print("[hindsight] recall status=%s hits=%d" % (r.status_code, len(texts)), flush=True)
        return texts
    except Exception as e:
        print("[hindsight] recall failed %s: %s" % (type(e).__name__, str(e)[:150]), flush=True)
        return None
