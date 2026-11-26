"""Relay self-registration: the phone pushes its current tunnel URL.

The Nous relay rides a Cloudflare quick tunnel whose hostname changes on every
cloudflared restart, which used to leave the NOUS_RELAY_BASE_URL env var stale
until someone updated it by hand. The phone's watchdog POSTs the fresh base URL
here, authenticated with the same relay key the service already holds, and the
agent prefers this stored URL over the env default.
"""
import os
from urllib.parse import urlparse

from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel

from ..db import SessionLocal
from ..models import ServiceSetting

router = APIRouter(prefix="/api/relay", tags=["relay"])

# Only quick-tunnel hosts are accepted, so this endpoint can never redirect
# model traffic to an arbitrary server.
ALLOWED_HOST_SUFFIX = ".trycloudflare.com"
# Hermes1 fixed public address (Tailscale Funnel). Exact host only, no suffix match.
ALLOWED_EXACT_HOSTS = {"localhost-0.tailb24614.ts.net"}


class RelayUrl(BaseModel):
    base_url: str


@router.post("/url")
@router.post("/nous-url")  # alias: Hermes1 push script posts here
def set_relay_url(body: RelayUrl, request: Request):
    expect = os.getenv("NOUS_RELAY_API_KEY", "").strip()
    if not expect:
        raise HTTPException(503, "relay key not configured")
    if request.headers.get("Authorization", "") != "Bearer " + expect:
        raise HTTPException(403, "bad key")
    url = body.base_url.strip().rstrip("/")
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname or not (u.hostname.endswith(ALLOWED_HOST_SUFFIX) or u.hostname in ALLOWED_EXACT_HOSTS):
        raise HTTPException(400, "only https *.trycloudflare.com URLs are accepted")
    db = SessionLocal()
    try:
        row = db.get(ServiceSetting, "nous_relay_base_url")
        if row is None:
            row = ServiceSetting(key="nous_relay_base_url")
        row.value = url
        db.add(row)
        db.commit()
    finally:
        db.close()
    return {"ok": True}


@router.post("/agent-url")
def set_agent_url(body: RelayUrl, request: Request):
    """Phone agent API tunnel (port 8642, tools enabled), same auth and host rule as /url."""
    expect = os.getenv("NOUS_RELAY_API_KEY", "").strip()
    if not expect:
        raise HTTPException(503, "relay key not configured")
    if request.headers.get("Authorization", "") != "Bearer " + expect:
        raise HTTPException(403, "bad key")
    url = body.base_url.strip().rstrip("/")
    u = urlparse(url)
    if u.scheme != "https" or not u.hostname or not (u.hostname.endswith(ALLOWED_HOST_SUFFIX) or u.hostname in ALLOWED_EXACT_HOSTS):
        raise HTTPException(400, "only https *.trycloudflare.com URLs are accepted")
    db = SessionLocal()
    try:
        row = db.get(ServiceSetting, "hermes_agent_base_url")
        if row is None:
            row = ServiceSetting(key="hermes_agent_base_url")
        row.value = url
        db.add(row)
        db.commit()
    finally:
        db.close()
    return {"ok": True}
