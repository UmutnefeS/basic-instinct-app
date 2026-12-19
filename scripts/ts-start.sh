#!/bin/sh
echo "[ts-start] boot authkey_present=$([ -n "${TS_AUTHKEY:-}" ] && echo yes || echo no) exit_node=${TS_EXIT_NODE:-none} host=${TS_HOSTNAME:-none}"
# Start a userspace Tailscale node when TS_AUTHKEY is set, then run the app.
if [ -n "$TS_AUTHKEY" ]; then
  mkdir -p /tmp/tsstate
  tailscaled --tun=userspace-networking --socks5-server=127.0.0.1:1055 \
    --statedir=/tmp/tsstate --socket=/tmp/ts.sock >/tmp/tailscaled.log 2>&1 &
  for i in $(seq 1 20); do [ -S /tmp/ts.sock ] && break; sleep 1; done
  EXIT_ARGS=""
  [ -n "${TS_EXIT_NODE:-}" ] && EXIT_ARGS="--exit-node=${TS_EXIT_NODE} --exit-node-allow-lan-access=false"
  tailscale --socket=/tmp/ts.sock up --authkey="$TS_AUTHKEY" \
    --hostname="${TS_HOSTNAME:-basic-instinct}" --accept-dns=false $EXIT_ARGS || true
  tailscale --socket=/tmp/ts.sock status 2>&1 | head -10
if [ -n "${TS_EXIT_NODE:-}" ]; then
  for i in 1 2 3 4 5 6; do
    EGR=$(curl -sS --max-time 15 --socks5 127.0.0.1:1055 https://api.ipify.org 2>&1)
    case "$EGR" in
      *cannot*|*error*|"") sleep 5 ;;
      *) echo "[tailscale] egress-ip: $EGR"; break ;;
    esac
    sleep 5
  done
fi
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
