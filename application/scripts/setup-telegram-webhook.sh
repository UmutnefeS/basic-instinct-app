#!/usr/bin/env bash
set -euo pipefail
: "${TELEGRAM_BOT_TOKEN:?TELEGRAM_BOT_TOKEN required}"
: "${PUBLIC_BASE_URL:?PUBLIC_BASE_URL required}"
SECRET="${TELEGRAM_WEBHOOK_SECRET:-}"
URL="${PUBLIC_BASE_URL%/}/telegram/webhook"
# Telegram expects publicly reachable HTTPS URL hitting API service if exposed directly; in this repo API is on 8080.
# If PUBLIC_BASE_URL points to web, user may proxy /telegram/webhook to API. We set as provided + /telegram/webhook? no: default to API base if given separately.
# Prefer TELEGRAM_WEBHOOK_URL override.
WEBHOOK_URL="${TELEGRAM_WEBHOOK_URL:-${URL}}"
DATA=( -d "url=${WEBHOOK_URL}" )
if [[ -n "$SECRET" ]]; then
  DATA+=( -d "secret_token=${SECRET}" )
fi
curl -sS -X POST "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" "${DATA[@]}" && echo
