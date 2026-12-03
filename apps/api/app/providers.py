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
        "key_env": ("GROQ_API_KEY",),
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
            "upstage/solar-mini4:free",
            "tencent/hy4-flash:free",
            "stepfun/step-3.7-flash:free",
            "meituan/longcat-2.5:free",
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
    "milionseek": {
        "label": "Milionseek",
        "base_url": "https://100milionseek.top/v1",
        "key_env": ("MILIONSEEK_API_KEY",),
        "models": ("deepseek-v4.1-flash-free", "jev-1.13-free"),
    },
    "deepai": {
        "label": "DeepAI / GLM (free status unverified)",
        "base_url": "http://212.16.87.144:10087/v1",
        "base_url_env": "DEEPAI_BASE_URL",
        "key_env": (),  # disabled 2026-12-03 (Mustafa): key removed from env
        "models": ("glm-5.3-flash", "deepseek-v4.1-flash", "mimo-2.6-flash", "qwen-3.8-flash", "minimax-m3.1-flash", "muse-ember", "solar-mini-4", "gpt-6-luna", "mimo-2.6-pro", "glyph-cluster", "deepai-cyber", "rc-deepseek", "rc-glm", "rc-qwen", "rc-gptoss"),
        "selectable": False,
        "note": "No verified free pricing. Added to inventory, model calls disabled.",
    },

    "selora": {'label': 'Selora (free status unverified)', 'base_url': 'https://api.selora.lol/v1', 'base_url_env': 'SELORA_BASE_URL', 'key_env': (), 'selectable': False, 'models': ('claude-fable-5', 'claude-fable-5-1', 'claude-haiku-4-5', 'claude-haiku-4-5-20251001', 'claude-haiku-5-5', 'claude-opus-4-6', 'claude-opus-4-7', 'claude-opus-4-8', 'claude-opus-5', 'claude-opus-5-5', 'claude-sonnet-5', 'claude-sonnet-5-5', 'deepseek-v4-pro', 'deepseek-v4.1-flash-1017', 'glm-5.3', 'glm-5.3-flash', 'gpt-5-6-luna', 'gpt-5-6-sol', 'gpt-6-astra', 'gpt-6-luna', 'gpt-6-sol', 'gpt-6.1-sol', 'hy4', 'kimi-k3', 'kimi-k3.1-pro'), 'selectable': False, 'note': 'No verified free pricing. Added to inventory, model calls disabled.'},

}


DEFAULT_NOUS_MODEL = "stepfun/step-3.7-flash:free"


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
    if pid == "nous" and model == "qwen/qwen4-max:free":
        return pid, provider_base_url(pid), provider_key(pid), model
    if p and p.get("selectable", True) and model in p["models"]:
        return pid, provider_base_url(pid), provider_key(pid), model
    if not settings.openai_api_key and provider_key("nous"):
        # OPENAI_* env removed 2026-12-03: service default is the Nous relay.
        return "nous", provider_base_url("nous"), provider_key("nous"), DEFAULT_NOUS_MODEL
    return "", settings.openai_base_url, settings.openai_api_key, settings.openai_model


def current_pair(user, settings):
    """(model, provider_label) currently in effect."""
    pid = (getattr(user, "model_provider", "") or "").strip()
    model = (getattr(user, "model_name", "") or "").strip()
    p = PROVIDERS.get(pid)
    if p and p.get("selectable", True) and model in p["models"]:
        return model, p["label"]
    if not settings.openai_api_key and provider_key("nous"):
        return DEFAULT_NOUS_MODEL, PROVIDERS["nous"]["label"] + " (default)"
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


def visible_models(pid):
    """Only verified free entries are offered. Existing DB selections are untouched."""
    p = PROVIDERS.get(pid) or {}
    if pid == 'nous':
        return tuple(m for m in p.get('models', ()) if m.endswith(':free'))
    if pid == 'milionseek':
        return tuple(m for m in p.get('models', ()) if m.endswith('-free'))
    if pid == 'openrouter':
        from .free_fallback import openrouter_free_models
        verified = set(openrouter_free_models())
        return tuple(m for m in p.get('models', ()) if m in verified)
    return ()
