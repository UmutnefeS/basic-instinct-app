"""SQLAlchemy 2 engine + session. SQLite by default (free hosting)."""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import get_settings

settings = get_settings()
url = settings.database_url
if url.startswith("sqlite"):
    path = url.split("///")[-1]
    if path and path != ":memory:":
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False})
else:
    engine = create_engine(url, pool_pre_ping=True, pool_recycle=240)

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from . import models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    _ensure_columns()


def _ensure_columns():
    """Lightweight migration: add columns introduced after the first deploy."""
    from sqlalchemy import inspect, text
    try:
        cols = {c["name"] for c in inspect(engine).get_columns("users")}
    except Exception:
        return
    wanted = {"model_provider": "VARCHAR(40)", "model_name": "VARCHAR(120)"}
    missing = [n for n in wanted if n not in cols]
    if not missing:
        return
    with engine.begin() as conn:
        for name in missing:
            conn.execute(text(f"ALTER TABLE users ADD COLUMN {name} {wanted[name]} DEFAULT ''"))
            conn.execute(text(f"UPDATE users SET {name} = '' WHERE {name} IS NULL"))
