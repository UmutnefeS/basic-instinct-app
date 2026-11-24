# BUILD-REPORT

Date: 2026-11-20 (UTC)
Repo: basic-instinct (~/src/basic-instinct)

## Scope completed

Implemented a full monorepo/compose scaffold and application code per CAT.md (Phases 1-4) with no intentional TODO stubs in core paths.

### Infrastructure & repo
- `docker-compose.yml`: services `postgres`, `api`, `worker`, `web` with ports/healthcheck/env wiring, volumes, and prompt mounts. `docker compose config` passes (with `.env` present).
- `.env.example`: all specified vars included.
- `.gitignore`, `LICENSE` (MIT).
- `prompts/ROOT.md`, `prompts/WORKER.md`.
- `scripts/setup-telegram-webhook.sh`, `scripts/teardown-telegram-webhook.sh` (bash syntax checked).

### API (FastAPI, `apps/api`)
- Postgres/SQLAlchemy models: users, sessions, login_codes, preferences, vault_items, connector_accounts, trusted_links, invites, mail_messages, telegram_link_codes, agent_actions, worker_jobs.
- Auth/session: dev login, phone+code request/verify (dev code `000000` when `DEV_LOGIN=1`), cookie/bearer session handling, `/me`, workspace contact + Telegram link-code generation.
- Vault: encrypted-at-rest secrets (Fernet, key derived from `VAULT_MASTER_KEY` or dev fallback), sections `logins/cards/personal/agent`, CRUD routes; GET/list responses never return raw secrets.
- Connectors: registry and implementations for `google`, `outlook`, `linear`, `notion`, `github`, `slack`, `granola`; routes for list/start/callback/connect-token/disconnect. Missing env/config returns structured 501/missing-env responses while app remains runnable; Granola token-connect path supported.
- Trusted/A2A: request/accept/block/pause (per-link and global), connection-paused enforcement, `/a2a/in` delivers to target Telegram chat only for active trusted links and unpaused connections.
- Mail: inbound webhook ingest, dev inject, inbox/list/read, outbound send with confirmation gate semantics (`pending_confirmation` unless confirmed) and Resend/SMTP/dry-run execution paths.
- Telegram: webhook endpoint with optional secret validation, `/start <code>` chat linking, message handling, inline confirm/cancel callbacks persisted/executed for sensitive actions.
- Agent/tooling: root prompt loading, OpenAI-compatible LLM chat path when `OPENAI_API_KEY` set, simple JSON tool-dispatch protocol plus heuristic fallback when unset; tools for vault listing (metadata only), connector reads/actions, mail, a2a, browser job dispatch, preference memory, draft helper. Sensitive actions (mail send, Slack post, spend-like browser tasks, etc.) require confirmation flow.
- Worker integration: job create/get (user), internal job fetch/update, server-side `fill_from_vault` endpoint restricted to job-allowed handles.

### Worker (Playwright, `apps/worker`)
- Separate compose service/container (`worker`, port 8081, `shm_size: 1gb`) with Playwright image base.
- `/health`, `/run` endpoints; background job execution that fetches job details and reports status/results back to API.
- Browser automation loop with screenshot capture, basic LLM-assisted planning hook, spend/checkout detection leading to `needs_confirmation`, and server-side vault fill retrieval (no secret echo in outputs by design).

### Web (Next.js App Router, `apps/web`)
- Pages/routes: `/login`, `/workspace`, `/vault`, `/connectors`, `/trusted`, `/preferences`, `/join/[slug]` (+ app layout/nav, root redirect).
- API client helper with credentialed requests to `NEXT_PUBLIC_API_BASE_URL`.
- UI branded as "Basic Instinct" (no Instinct wordmark/logo).

## Validation performed
- `python3 -m compileall -q apps/api/app apps/worker/app` — PASS.
- `bash -n scripts/setup-telegram-webhook.sh scripts/teardown-telegram-webhook.sh` — PASS.
- `docker compose config` — PASS (after creating local `.env` from `.env.example` for interpolation; `.env` is gitignored).
- `git` status checked; commits prepared per milestone.

## What works (structurally/in code)
- Compose stack definition and service wiring.
- DB schema/model coverage for specified domains.
- Auth, encrypted vault storage semantics, and core REST route surface.
- Connector framework with all 7 providers represented and missing-env-safe connect behavior.
- Telegram webhook/linking/agent loop and confirmation-callback plumbing.
- Mail ingest/store/send code paths including dry-run fallback.
- Trusted-link/A2A enforcement logic.
- Browser worker service, job lifecycle, and vault-fill mechanism.
- Web workspace shell and required pages.

## What remains / not fully verified
- **Runtime end-to-end**: `docker compose build/up` and live service interaction not executed in this environment; container builds (especially Node/Playwright deps) and runtime networking should be verified in Docker-capable environment.
- **Web build**: `npm install`/`next build` not run here (dependencies not installed); TypeScript/Next build should be validated in CI or local Docker build.
- **External integrations require real secrets/config**: Telegram bot token + public webhook URL, Google/Microsoft/Linear/Notion/GitHub/Slack OAuth apps, Granola token/API details, LLM API key/base URL/model, Resend/SMTP/mail routing, and `PUBLIC_BASE_URL`/`API_BASE_URL` correctness.
- **Connector depth**: implemented baseline OAuth/read/search actions; full product-surface parity (all Gmail/Calendar/Drive/Tasks/Docs/Sheets/Slides operations, full Outlook/Linear/Notion/GitHub/Slack action sets, Granola API specifics) depends on provider permissions, scopes, and further endpoint-level implementation/testing.
- **Telegram webhook exposure**: in compose, API listens on 8080; production/public setup must route Telegram webhook traffic to API (or proxy) over HTTPS and set `TELEGRAM_WEBHOOK_URL`/secrets appropriately.
- **Security/ops hardening**: production-grade auth (SMS provider), CSRF/rate-limiting, secret rotation, migrations (Alembic), audit logging, stronger agent/tool sandboxing, and comprehensive tests are not included.
- **LLM behavior**: tool-calling is a simple prompt/JSON protocol and may need provider-specific tuning; without `OPENAI_API_KEY` agent runs in limited heuristic mode.

## Notes
- No raw secrets are printed in this report or build artifacts. Local `.env` (copied from example for config validation) remains gitignored.
- Features depending on missing env vars are designed to fail clearly (501/missing-env or explicit error responses) without taking down the rest of the stack.
