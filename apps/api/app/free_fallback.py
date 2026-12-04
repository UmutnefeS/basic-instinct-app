"""Ordered free-only fallback candidates. No private keys or payloads in diagnostics."""
import logging
import os
import time
import httpx
from .providers import PROVIDERS, provider_key, provider_base_url

logger=logging.getLogger(__name__)
_CACHE=(0,())


def openrouter_free_models():
    global _CACHE
    if time.time()-_CACHE[0]<900:return _CACHE[1]
    try:
        with httpx.Client(timeout=10) as c:
            r=c.get('https://openrouter.ai/api/v1/models');r.raise_for_status();data=r.json()['data']
        from decimal import Decimal
        models=tuple(x['id'] for x in data if x['id'].endswith(':free') and x.get('pricing') and all(Decimal(str(x['pricing'].get(k,'-1')))==0 for k in ('prompt','completion')))
        _CACHE=(time.time(),models)
        return models
    except Exception as exc:
        logger.warning('Free catalog unavailable provider=openrouter type=%s',type(exc).__name__)
        return ()


def candidates(primary,nous_base=None):
    # Primary is the owner's existing selection. Fallbacks are verified free only.
    seen={(primary[0],primary[3])}
    yield primary
    key=provider_key('nous')
    if key:
        for model in PROVIDERS['nous']['models']:
            if model.endswith(':free') and ('nous',model) not in seen:
                seen.add(('nous',model))
                yield ('nous',nous_base or provider_base_url('nous'),key,model)
    key=provider_key('openrouter')
    if key:
        for model in openrouter_free_models():
            if ('openrouter',model) not in seen:
                seen.add(('openrouter',model));yield ('openrouter',provider_base_url('openrouter'),key,model)
    key=provider_key('milionseek')
    if key:
        for model in PROVIDERS['milionseek']['models']:
            if model.endswith('-free') and ('milionseek',model) not in seen:
                seen.add(('milionseek',model));yield ('milionseek',provider_base_url('milionseek'),key,model)
    # Extra free links (2026-12-04, owner order): milionseek a/b, then Gemini 3.5 flash-lite
    # on both AI Studio keys. Keys come only from env; Gemini 2.5 is gone (404) and not used.
    for env in ('MILIONSEEK_API_KEY_A','MILIONSEEK_API_KEY_B'):
        k=os.getenv(env,'').strip()
        if k:
            yield ('milionseek',provider_base_url('milionseek'),k,'deepseek-v4.1-flash-free')
    for env in ('GEMINI_API_KEY','GOOGLE_API_KEY_UMUTTNEFES'):
        k=os.getenv(env,'').strip()
        if k:
            yield ('gemini',provider_base_url('gemini'),k,'gemini-3.5-flash-lite')
