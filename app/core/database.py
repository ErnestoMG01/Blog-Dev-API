import logging
import re
import time

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import normalize_postgres_url, settings

logger = logging.getLogger("blog_dev.database")

database_url = normalize_postgres_url(settings.database_url)


def _prepare_database_url(raw_url: str) -> str:
    """Ajusta parámetros necesarios para Supabase/Postgres sin tocar secretos."""

    url = normalize_postgres_url(raw_url)
    if not url.startswith("postgresql+psycopg"):
        return url
    try:
        parsed = make_url(url)
        query = dict(parsed.query)
        host = (parsed.host or "").lower()
        if "supabase" in host:
            # El pooler de Supabase exige TLS; si la URL no lo declara, se agrega.
            if not query.get("sslmode"):
                query["sslmode"] = "require"
        query.setdefault("application_name", "blog-dev-api")
        return parsed.set(query=query).render_as_string(hide_password=False)
    except Exception:
        return url


database_url = _prepare_database_url(database_url)
_is_sqlite_primary = database_url.startswith("sqlite")

if _is_sqlite_primary:
    connect_args: dict = {"check_same_thread": False}
elif database_url.startswith("postgresql+psycopg"):
    connect_args = {
        "connect_timeout": settings.database_connect_timeout,
        "prepare_threshold": None,
    }
else:
    connect_args = {}

_primary_init_error: Exception | None = None
try:
    engine = create_engine(
        database_url,
        connect_args=connect_args,
        pool_pre_ping=not _is_sqlite_primary,
        pool_recycle=300 if not _is_sqlite_primary else -1,
    )
except Exception as exc:  # driver ausente o URL inválida: se usa el respaldo SQLite
    engine = None
    _primary_init_error = exc

fallback_url = settings.database_fallback_url or "sqlite:///./blog_dev_fallback.db"
fallback_engine = create_engine(
    fallback_url,
    connect_args={"check_same_thread": False} if fallback_url.startswith("sqlite") else {},
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
FallbackSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=fallback_engine)


class Base(DeclarativeBase):
    pass


_primary_ready = False
_fallback_ready = False
_using_fallback = False
_last_probe = 0.0
_last_error: str | None = None
_last_error_detail: str | None = None
_last_error_hint: str | None = None


def _redact(value: str) -> str:
    text_value = str(value)
    text_value = re.sub(
        r"(?i)(password|passwd|pwd)\s*=\s*[^\s&;]+", r"\1=***", text_value
    )
    text_value = re.sub(
        r"(?i)(postgres(?:ql)?(?:\+psycopg)?://[^:\s/@]+:)[^@\s]+@", r"\1***@", text_value
    )
    text_value = re.sub(r"(?i)(dbname)\s*=\s*[^\s&;]+", r"\1=***", text_value)
    cleaned = text_value.strip()
    return cleaned if len(cleaned) <= 400 else f"{cleaned[:397]}..."


def _hint_for_error(detail: str) -> str | None:
    low = detail.lower()
    if "password authentication failed" in low or "authentication failed" in low:
        return (
            "Supabase rechazó las credenciales. Verifica la contraseña de la base y que "
            "los caracteres especiales estén codificados en la URL (por ejemplo @ = %40)."
        )
    if "ssl" in low:
        return "Problema de TLS. Agrega sslmode=require a la URL de PostgreSQL."
    if (
        ("tenant/user" in low and "not found" in low)
        or "tenant or user not found" in low
        or "project not found" in low
        or "enotfound" in low
    ):
        return (
            "Supabase no reconoce el proyecto/tenant de la URL. Verifica el project ref "
            "y, si el proyecto está pausado o eliminado, reactívalo/restáuralo en el panel "
            "de Supabase. La API seguirá funcionando con el respaldo SQLite mientras tanto."
        )
    if "getaddrinfo" in low or "name or service not known" in low or "nodename nor servname" in low:
        return (
            "No se pudo resolver el host. Usa la cadena del Connection Pooler de Supabase "
            "(IPv4) y revisa que el host esté escrito correctamente."
        )
    if "timeout" in low or "timed out" in low or "could not connect" in low:
        return (
            "Tiempo de espera agotado. Puede ser un proyecto pausado, un firewall o que la "
            "URL no sea la del pooler IPv4 de Supabase."
        )
    if "ssl" in low:
        return "Problema de TLS. Agrega sslmode=require a la URL de PostgreSQL."
    if "does not exist" in low and "database" in low:
        return "La base de datos indicada no existe en el servidor."
    if "no module named 'psycopg'" in low or "psycopg" in low and "module" in low:
        return "Falta el driver psycopg (v3). Ejecuta pip install -r requirements.txt."
    return None


def _safe_target(url: str) -> str:
    try:
        parsed = make_url(url)
        backend = parsed.get_backend_name()
        if backend == "sqlite":
            return parsed.render_as_string(hide_password=True)
        return f"{backend}://{parsed.host or '?'}:{parsed.port or '?'}/{parsed.database or ''}"
    except Exception:
        return "desconocido"


def get_active_session_factory(force_probe: bool = False):
    global _primary_ready, _fallback_ready, _using_fallback
    global _last_probe, _last_error, _last_error_detail, _last_error_hint

    if _is_sqlite_primary:
        if not _primary_ready:
            Base.metadata.create_all(bind=engine)
            _primary_ready = True
        return SessionLocal

    if engine is None:
        if not _fallback_ready:
            Base.metadata.create_all(bind=fallback_engine)
            _fallback_ready = True
        _using_fallback = True
        if _last_error is None and _primary_init_error is not None:
            _last_error = _primary_init_error.__class__.__name__
            _last_error_detail = _redact(_primary_init_error)
            _last_error_hint = _hint_for_error(_last_error_detail)
            logger.warning(
                "Base primaria no inicializable (%s): %s", _last_error, _last_error_detail
            )
        return FallbackSessionLocal

    now = time.monotonic()
    probe_interval = max(10, settings.database_probe_seconds)
    should_probe = force_probe or (not _primary_ready and not _using_fallback) or (
        _using_fallback and (now - _last_probe) > probe_interval
    )

    if should_probe:
        _last_probe = now
        was_fallback = _using_fallback
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            Base.metadata.create_all(bind=engine)
            _primary_ready = True
            _using_fallback = False
            _last_error = None
            _last_error_detail = None
            _last_error_hint = None
            if was_fallback:
                logger.info("Conexión a la base primaria restablecida (%s)", _safe_target(database_url))
        except Exception as exc:
            _using_fallback = True
            _last_error = exc.__class__.__name__
            _last_error_detail = _redact(exc)
            _last_error_hint = _hint_for_error(_last_error_detail)
            if not _fallback_ready:
                Base.metadata.create_all(bind=fallback_engine)
                _fallback_ready = True
            if not was_fallback:
                logger.warning(
                    "Base primaria no disponible (%s): %s",
                    _last_error,
                    _last_error_detail,
                )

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
        "primary_error_detail": _last_error_detail,
        "primary_error_hint": _last_error_hint,
        "database_target": _safe_target(database_url),
        "fallback_url": _safe_target(fallback_url) if _using_fallback else None,
    }


def get_db():
    factory = get_active_session_factory()
    db = factory()
    try:
        yield db
    finally:
        db.close()
