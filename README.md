---
title: Basic Instinct
emoji: 🕊️
colorFrom: gray
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
---

# Basic Instinct

Open-source Instinct-style personal agent. You text it on **Telegram**; this website is the
control panel (workspace, vault, connectors, trusted people, preferences). Architecture and
visual system clone the Instinct product family. **Not affiliated** with Spear Street Technology.
No WhatsApp, no iMessage, no SMS. MIT licensed.

## Run locally (Docker Compose)

```bash
cp .env.example .env          # fill TELEGRAM_BOT_TOKEN, OPENAI_API_KEY, VAULT_MASTER_KEY
docker compose up --build
# open http://localhost:3000  (web)  /  http://localhost:8080  (api)
```

## Run free on Hugging Face Spaces (this repo)

1. Create a free **Docker** Space, push this repo (HTTPS git, no SSH needed).
2. In Space **Settings → Variables and secrets**, add:
   - `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET`
   - `OPENAI_API_KEY` (Groq free `gsk_...` or Nous Portal), `OPENAI_BASE_URL`, `OPENAI_MODEL`
   - `VAULT_MASTER_KEY` (any long random string), `PUBLIC_BASE_URL=https://<your-space>.hf.space`
   - `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GOOGLE_REDIRECT_URI=https://<your-space>.hf.space/api/connectors/google/callback`
3. The Space gives you public HTTPS automatically. Set the Telegram webhook:
   `bash scripts/set-webhook.sh https://<your-space>.hf.space`
4. Open the Space URL, log in (dev login), link Telegram from Preferences, talk to your agent.

The agent brain runs on a **free** OpenAI-compatible endpoint (Groq `openai/gpt-oss-120b` or
Nous Portal `:free` models). SQLite keeps everything in one container; no paid database.

## Layout

- `apps/api` — FastAPI (HTTP + Telegram webhook + mail), SQLAlchemy, Fernet vault.
- `apps/web` — Next.js 15 App Router, static export served by the API.
- `prompts/ROOT.md` — agent identity. `prompts/WORKER.md` — browser operator (unused in v1).

## Notes

Vault secrets are encrypted at rest; the API and the model only ever see labels + handles + last4.
Connectors other than Google show "Connect" (coming) in v1. Mail is stored / dry-run until a
provider key is set.
