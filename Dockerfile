# --- Stage 1: build the Next.js static frontend ---
FROM node:22-slim AS web
WORKDIR /web
COPY apps/web/package.json ./
RUN npm install --no-audit --no-fund
COPY apps/web/ ./
ENV NEXT_PUBLIC_API_URL=""
RUN npm run build

# --- Stage 2: Python runtime serving API + static frontend ---
FROM python:3.12-slim
WORKDIR /app
# Ortak skill deposu icin git + ssh istemcisi (start-with-skills.sh kullanir).
RUN apt-get update && apt-get install -y --no-install-recommends git openssh-client ca-certificates \
 && rm -rf /var/lib/apt/lists/*
COPY start-with-skills.sh /app/start-with-skills.sh
RUN chmod 0755 /app/start-with-skills.sh
COPY apps/api/requirements.txt ./apps/api/requirements.txt
RUN pip install --no-cache-dir -r apps/api/requirements.txt
COPY apps/api/ ./apps/api/
COPY prompts/ ./prompts/
COPY --from=web /web/out ./apps/web/out
ENV PYTHONUNBUFFERED=1 \
    DATABASE_URL=sqlite:////data/basic_instinct.db \
    PORT=7860
EXPOSE 7860
WORKDIR /app/apps/api

# Tailscale (userspace) so the bot can join the tailnet when TS_AUTHKEY is set
ARG TS_VERSION=1.106.6
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl; \
    curl -fsSL -o /tmp/ts.tgz "https://pkgs.tailscale.com/stable/tailscale_${TS_VERSION}_amd64.tgz"; \
    tar -xzf /tmp/ts.tgz -C /tmp; \
    install -m 0755 "/tmp/tailscale_${TS_VERSION}_amd64/tailscale" /usr/local/bin/tailscale; \
    install -m 0755 "/tmp/tailscale_${TS_VERSION}_amd64/tailscaled" /usr/local/bin/tailscaled; \
    rm -rf /tmp/ts.tgz "/tmp/tailscale_${TS_VERSION}_amd64"; \
    apt-get clean; rm -rf /var/lib/apt/lists/*
COPY scripts/ts-start.sh /app/scripts/ts-start.sh
RUN chmod +x /app/scripts/ts-start.sh
CMD ["sh", "/app/scripts/ts-start.sh"]
