"""Provider/model registry for the /model picker.

Model lists come from the real Hermes configurations (phone Termux profiles
and the Render deployment) and this app's own live config. Free tiers only.
Keys are read from env at call time so a provider appears as soon as its key
is set; a provider without a key shows as unavailable in the picker.
"""
import os

PROVIDERS = {
    "groq": {
        "label": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "key_env": ("GROQ_API_KEY", "OPENAI_API_KEY"),
        # Live config of this service (OPENAI_MODEL).
        "models": ("openai/gpt-oss-120b",),
    },
    "gemini": {
        "label": "Google AI Studio",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
        "key_env": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
        # Phone Hermes default profile + Render Hermes live config.
        "models": ("gemini-3.1-flash-lite", "gemini-3.5-flash-lite"),
        # Auto-fallback prefers 3.5-flash-lite: larger free daily quota (~500
        # req/day) than the other Flash models (2026-11-19 measurement).
        "fallback_model": "gemini-3.5-flash-lite",
    },
    "openrouter": {
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "key_env": ("OPENROUTER_API_KEY",),
        # Config-referenced stepfun/step-3.7-flash:free was delisted; these are
        # the live :free catalog entries (fetched 2026-11-20).
        "models": (
            "baidu/ernie-5.5-flash-preview:free",
            "dots-studio/dots-3-note-preview:free",
            "google/gemma-4-26b-a4b-it:free",
            "google/gemma-4-31b-it:free",
            "inclusionai/ling-3.2-flash:free",
            "liquid/lfm-3-1.7b:free",
            "nvidia/nemotron-3-nano-omni-30b-a3b-reasoning:free",
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "nvidia/nemotron-3.5-lightning:free",
            "nvidia/nemotron-3.5-super-vl:free",
            "particle-ai/particle-1:free",
            "recursive/flint-v1.0:free",
        ),
    },
    "nous": {
        "label": "Nous (telefon)",
        # Relay: phone Hermes API server over its tunnel. Hermes owns the Nous
        # OAuth refresh loop; this app never sees or copies those tokens. The
        # per-request "provider": "nous" body field selects the Nous backend
        # (gateway api_server: explicit provider overrides are always honored).
        "base_url": "https://market-advert-tree-usr.trycloudflare.com/p/instinct/v1",
        "base_url_env": "NOUS_RELAY_BASE_URL",
        "key_env": ("NOUS_RELAY_API_KEY",),
        # Free models per portal.nousresearch.com/models (fetched 2026-11-20).
        "models": (
            "qwen/qwen4-max:free",
            "meituan/longcat-2.5:free",
            "stepfun/step-3.7-flash:free",
            "tencent/hy4-flash:free",
            "upstage/solar-mini4:free",
        ),
        "extra_body": {"provider": "nous"},
        "note": "Telefon açık ve tünel aktif olmalı; yanıtlar telefondaki Hermes üzerinden gelir.",
        # A relay turn runs the phone agent end to end, slower than a direct API.
        "timeout": 150,
    },
    "ninerouter": {
        "label": "9Router (AI Ultra)",
        # Mustafa's own AI Ultra subscription behind his 9Router endpoint.
        # Tailscale host (https); env override keeps the URL out of redeploys.
        "base_url": "https://oracle-ubuntu.tailcadd37.ts.net:8443/v1",
        "base_url_env": "NINEROUTER_BASE_URL",
        "key_env": ("NINEROUTER_API_KEY",),
        # Model list as provided by Mustafa (2026-11-20).
        "models": (
            "ag/gemini-4-hydrogen",
            "ag/gemini-4-argon",
            "ag/gemini-4-carbon",
            "ag/claude-opus-4-6-thinking",
            "ag/claude-sonnet-4-6",
            "ag/gemini-3.8-flash",
        ),
    },
}


def provider_base_url(pid: str) -> str:
    p = PROVIDERS.get(pid)
    if not p:
        return ""
    env_name = p.get("base_url_env")
    if env_name:
        v = os.getenv(env_name, "").strip()
        if v:
            return v
    return p["base_url"]


def provider_key(pid: str) -> str:
    p = PROVIDERS.get(pid)
    if not p:
        return ""
    for name in p["key_env"]:
        v = os.getenv(name, "").strip()
        if v:
            return v
    return ""


def selection(user, settings):
    """Effective (provider_id, base_url, api_key, model).

    The user's stored preference wins when it names a known provider+model;
    otherwise the service default (OPENAI_* env) is used. api_key may be
    empty; the caller reports that to the user.
    """
    pid = (getattr(user, "model_provider", "") or "").strip()
    model = (getattr(user, "model_name", "") or "").strip()
    p = PROVIDERS.get(pid)
    if p and model in p["models"]:
        return pid, provider_base_url(pid), provider_key(pid), model
    return "", settings.openai_base_url, settings.openai_api_key, settings.openai_model


def current_pair(user, settings):
    """(model, provider_label) currently in effect."""
    pid = (getattr(user, "model_provider", "") or "").strip()
    model = (getattr(user, "model_name", "") or "").strip()
    p = PROVIDERS.get(pid)
    if p and model in p["models"]:
        return model, p["label"]
    label = "Custom"
    base = (settings.openai_base_url or "").rstrip("/")
    for p in PROVIDERS.values():
        if p["base_url"].rstrip("/") == base:
            label = p["label"]
            break
    return settings.openai_model, label + " (default)"


def describe_current(user, settings) -> str:
    model, label = current_pair(user, settings)
    return model + " via " + label
