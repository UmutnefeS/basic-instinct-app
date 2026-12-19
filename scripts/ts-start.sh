#!/bin/sh
# Start a userspace Tailscale node when TS_AUTHKEY is set, then run the app.
if [ -n "$TS_AUTHKEY" ]; then
  mkdir -p /tmp/tsstate
  tailscaled --tun=userspace-networking --socks5-server=127.0.0.1:1055 \
    --statedir=/tmp/tsstate --socket=/tmp/ts.sock >/tmp/tailscaled.log 2>&1 &
  for i in $(seq 1 20); do [ -S /tmp/ts.sock ] && break; sleep 1; done
  tailscale --socket=/tmp/ts.sock up --authkey="$TS_AUTHKEY" \
    --hostname="${TS_HOSTNAME:-basic-instinct}" --accept-dns=false || true
  tailscale --socket=/tmp/ts.sock status 2>&1 | head -10
fi
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-7860}"
