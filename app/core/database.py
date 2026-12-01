import time
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from .config import settings

database_url = settings.database_url
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)

_is_sqlite_primary = database_url.startswith("sqlite")

if _is_sqlite_primary:
    connect_args: dict = {"check_same_thread": False}
elif database_url.startswith("postgresql+psycopg"):
    connect_args = {"connect_timeout": 4, "prepare_threshold": None}
else:
    connect_args = {}

engine = create_engine(
    database_url,
    connect_args=connect_args,
    pool_pre_ping=not _is_sqlite_primary,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

fallback_engine = create_engine(
    "sqlite:///./blog_dev_fallback.db",
    connect_args={"check_same_thread": False},
)
FallbackSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=fallback_engine)


class Base(DeclarativeBase):
    pass


_primary_ready = False
_fallback_ready = False
_using_fallback = False
_last_probe = 0.0
_last_error: str | None = None


def get_active_session_factory(force_probe: bool = False):
    global _primary_ready, _fallback_ready, _using_fallback, _last_probe, _last_error

    if _is_sqlite_primary:
        if not _primary_ready:
            Base.metadata.create_all(bind=engine)
            _primary_ready = True
        return SessionLocal

    now = time.monotonic()
    should_probe = force_probe or (not _primary_ready and not _using_fallback) or (
        _using_fallback and (now - _last_probe) > 60.0
    )

    if should_probe:
        _last_probe = now
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            Base.metadata.create_all(bind=engine)
            _primary_ready = True
            _using_fallback = False
            _last_error = None
        except Exception as exc:
            _using_fallback = True
            _last_error = exc.__class__.__name__
            if not _fallback_ready:
                Base.metadata.create_all(bind=fallback_engine)
                _fallback_ready = True

    return FallbackSessionLocal if _using_fallback else SessionLocal


def get_database_status(force_probe: bool = False) -> dict:
    get_active_session_factory(force_probe=force_probe)
    if _is_sqlite_primary:
        mode = "sqlite"
    elif _using_fallback:
        mode = "fallback_sqlite"
    else:
        mode = "connected"
    return {
        "database": mode,
        "primary_error": _last_error,
    }


def get_db():
    factory = get_active_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
