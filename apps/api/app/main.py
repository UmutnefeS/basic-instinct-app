"""FastAPI app: API + Telegram + mail, serves the built Next.js static frontend."""
import os
from fastapi import FastAPI, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from .db import init_db
from .auth import router as auth_router
from .routers import workspace, vault, connectors, trusted, invites, telegram, mail, sites, relay

app = FastAPI(title="Basic Instinct API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Data API under /api so it never collides with frontend page routes.
for r in (auth_router, workspace.router, vault.router, connectors.router,
          trusted.router, invites.router, mail.router):
    app.include_router(r, prefix="/api")
# Telegram webhook stays at root (/telegram/webhook) for a stable public path.
app.include_router(telegram.router)
# Phone relay self-registration (/api/relay/url).
app.include_router(relay.router)
# Owner-only published sites (/sites/<id>), session-cookie gated.
app.include_router(sites.router)


@app.on_event("startup")
def startup():
    init_db()


@app.post("/internal/hermes-test")
def hermes_test(payload: dict, x_test_secret: str = Header(default="")):
    import hmac
    sec = os.environ.get("HERMES_TEST_SECRET", "")
    if not sec or not hmac.compare_digest(sec, x_test_secret):
        return JSONResponse({"error": "no"}, status_code=403)
    from .agent import hermes_embed
    return hermes_embed.run(str(payload.get("task", ""))[:2000])


@app.get("/internal/rss")
def rss_probe(x_test_secret: str = Header(default="")):
    import hmac, psutil
    sec = os.environ.get("HERMES_TEST_SECRET", "")
    if not sec or not hmac.compare_digest(sec, x_test_secret):
        return JSONResponse({"error": "no"}, status_code=403)
    return {"self_rss_mb": round(psutil.Process().memory_info().rss / 1048576)}


@app.get("/health")
def health():
    return {"ok": True, "product": "Basic Instinct"}


# Serve the built Next.js static export (apps/web/out) if present.
STATIC_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "web", "out"))
if os.path.isdir(STATIC_DIR):
    app.mount("/_next", StaticFiles(directory=os.path.join(STATIC_DIR, "_next")), name="next")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        # Exact file (assets, etc.)
        candidate = os.path.normpath(os.path.join(STATIC_DIR, full_path))
        if candidate.startswith(STATIC_DIR) and os.path.isfile(candidate):
            return FileResponse(candidate)
        # Walk up path segments to the nearest index.html (handles /join/<slug>).
        parts = [p for p in full_path.split("/") if p]
        while parts:
            html = os.path.join(STATIC_DIR, *parts, "index.html")
            if os.path.isfile(html):
                return FileResponse(html)
            parts.pop()
        index = os.path.join(STATIC_DIR, "index.html")
        if os.path.isfile(index):
            return FileResponse(index)
        return JSONResponse({"error": "frontend not built"}, status_code=404)
