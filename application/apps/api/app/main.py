from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .db import init_db
from .config import get_settings

from .routers import workspace, vault, connectors, trusted, invites, telegram, mail, a2a, worker

settings = get_settings()

app = FastAPI(title="Basic Instinct API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        settings.public_base_url.rstrip("/"),
    ],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/health")
def health():
    return {"ok": True, "service": "api"}


# Auth & core routers
app.include_router(workspace.router)
app.include_router(vault.router)
app.include_router(connectors.router)
app.include_router(trusted.router)
app.include_router(invites.router)
app.include_router(telegram.router)
app.include_router(mail.router)
app.include_router(a2a.router)
app.include_router(worker.router)

from .routers import generated_apps
app.include_router(generated_apps.router)
