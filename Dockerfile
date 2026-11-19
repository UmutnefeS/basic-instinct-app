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
CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
