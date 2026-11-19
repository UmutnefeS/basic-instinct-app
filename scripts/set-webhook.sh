#!/usr/bin/env bash
# Usage: bash scripts/set-webhook.sh https://<your-space>.hf.space
set -euo pipefail
BASE="${1:?pass the public base URL}"
: "${TELEGRAM_BOT_TOKEN:?set TELEGRAM_BOT_TOKEN}"
SECRET="${TELEGRAM_WEBHOOK_SECRET:-}"
curl -sS "https://api.telegram.org/bot${TELEGRAM_BOT_TOKEN}/setWebhook" \
  -d "url=${BASE}/telegram/webhook" \
  -d "secret_token=${SECRET}" \
  -d "allowed_updates=[\"message\",\"edited_message\"]"
echo
