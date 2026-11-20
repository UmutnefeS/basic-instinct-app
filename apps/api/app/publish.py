"""Publish a draft site to a token-gated Cloudflare Worker.

One Worker per site, HTML embedded in the script. The page answers only when
the request carries the secret token (?k=...), so the link is private: anyone
without it gets a plain 404. Runs on the free Workers plan.
"""
import json
import re
import secrets
import httpx
from .config import get_settings

CF_API = "https://api.cloudflare.com/client/v4"

WORKER_JS = """const PAGE = %s;
const TOKEN = %s;
export default {
  async fetch(request) {
    const url = new URL(request.url);
    if (url.searchParams.get("k") !== TOKEN) return new Response("Not found", { status: 404 });
    return new Response(PAGE, { headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } });
  },
};
"""


def _account_id(headers: dict) -> str:
    with httpx.Client(timeout=30) as c:
        r = c.get(CF_API + "/accounts", headers=headers)
        data = r.json()
    accts = data.get("result") or []
    if not accts:
        raise RuntimeError("cloudflare_account_missing")
    return accts[0]["id"]


def _subdomain(headers: dict, acct: str) -> str:
    with httpx.Client(timeout=30) as c:
        r = c.get(f"{CF_API}/accounts/{acct}/workers/subdomain", headers=headers)
        data = r.json()
    sub = (data.get("result") or {}).get("subdomain")
    if not sub:
        raise RuntimeError("workers_subdomain_missing")
    return sub


def publish(html: str, title: str) -> dict:
    s = get_settings()
    if not s.cloudflare_api_token:
        return {"error": "CLOUDFLARE_API_TOKEN tanimli degil"}
    headers = {"Authorization": "Bearer " + s.cloudflare_api_token}
    slug = re.sub(r"[^a-z0-9]+", "-", (title or "site").lower())[:24].strip("-") or "site"
    script = "bi-" + slug + "-" + secrets.token_hex(3)
    secret = secrets.token_urlsafe(12)
    js = WORKER_JS % (json.dumps(html), json.dumps(secret))
    try:
        acct = _account_id(headers)
        sub = _subdomain(headers, acct)
    except Exception as e:
        return {"error": "Cloudflare hesap bilgisi alinamadi: " + str(e)[:150]}
    metadata = {"main_module": "worker.js", "compatibility_date": "2025-01-01"}
    files = {
        "metadata": (None, json.dumps(metadata), "application/json"),
        "worker.js": ("worker.js", js, "application/javascript+module"),
    }
    try:
        with httpx.Client(timeout=60) as c:
            r = c.put(f"{CF_API}/accounts/{acct}/workers/scripts/{script}", headers=headers, files=files)
            data = r.json()
            if not data.get("success"):
                return {"error": "worker yuklenemedi: " + str(data.get("errors"))[:200]}
            r2 = c.put(f"{CF_API}/accounts/{acct}/workers/scripts/{script}/subdomain",
                       headers=headers, json={"enabled": True})
            d2 = r2.json()
            if not d2.get("success"):
                return {"error": "workers.dev etkinlestirilemedi: " + str(d2.get("errors"))[:200]}
    except Exception as e:
        return {"error": "Cloudflare istegi basarisiz: " + str(e)[:150]}
    return {"script_name": script, "token": secret,
            "url": "https://" + script + "." + sub + ".workers.dev/?k=" + secret}
