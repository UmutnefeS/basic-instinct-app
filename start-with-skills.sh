#!/bin/sh
# Ortak skill deposunu (hermes-skills) acilista cekip install-remote.sh calistirir,
# sonra imajin asil komutunu calistirir. Render'da kalici disk yok; her acilista tazelenir.
# Kullanim: sh start-with-skills.sh <komut...>  ya da SKILLS_EXEC_CMD env degiskeni.
# Env: HERMES_SKILLS_KEY (base64 private key), SKILLS_HOST (hermes2|basic)
set -u
HOST_NAME="${SKILLS_HOST:-basic}"
KEY_B64="${HERMES_SKILLS_KEY:-}"
if [ -n "$KEY_B64" ]; then
  mkdir -p /tmp/hk
  if printf '%s' "$KEY_B64" | base64 -d > /tmp/hk/k 2>/dev/null; then
    chmod 600 /tmp/hk/k
    GIT_SSH_COMMAND="ssh -i /tmp/hk/k -o StrictHostKeyChecking=accept-new"
    export GIT_SSH_COMMAND
  else
    echo "[skills] anahtar cozulemedi"
  fi
else
  echo "[skills] HERMES_SKILLS_KEY bos"
fi
rm -rf /tmp/hs
if command -v git >/dev/null 2>&1; then
  if git clone -q --depth 1 git@github.com:UmutnefeS/hermes-skills.git /tmp/hs 2>/tmp/hs-clone.err; then
    echo "[skills] depo alindi"
  else
    echo "[skills] depo alinamadi: $(tail -2 /tmp/hs-clone.err 2>/dev/null | tr '\n' ' ')"
  fi
else
  echo "[skills] git yok, depo alinamadi"
fi
if [ -f /tmp/hs/tools/install-remote.sh ]; then
  HOST="$HOST_NAME" REPO_URL=git@github.com:UmutnefeS/hermes-skills.git sh /tmp/hs/tools/install-remote.sh || echo "[skills] install-remote rc=$?"
else
  echo "[skills] install-remote.sh yok, kurulum atlandi"
fi
if [ "$#" -gt 0 ]; then
  exec "$@"
fi
if [ -n "${SKILLS_EXEC_CMD:-}" ]; then
  exec sh -c "$SKILLS_EXEC_CMD"
fi
echo "[skills] calistirilacak komut yok" >&2
exit 1
