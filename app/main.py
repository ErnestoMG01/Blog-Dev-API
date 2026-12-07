import os
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.core.database import Base, get_active_session_factory, get_database_status, get_db
from sqlalchemy.orm import Session
from app.models import content, portfolio  # noqa: F401
from app.api.v1.api import router as api_router
from app.models.content import Content
from app.models.portfolio import PortfolioSection
from app.services.portfolio_seed import ensure_portfolio_seeded


def try_init_database(force_probe: bool = False) -> dict:
    status_info = get_database_status(force_probe=force_probe)
    try:
        factory = get_active_session_factory()
        with factory() as seed_db:
            ensure_portfolio_seeded(seed_db)
    except Exception:
        pass
    return status_info


try_init_database(force_probe=True)

app = FastAPI(title="Blog Dev CMS API", version="1.0.0")
allowed_origins = settings.allowed_origins
if settings.cors_origins:
    allowed_origins = settings.cors_origins

app.add_middleware(
    CORSMiddleware,
    allow_origins=[origin.strip() for origin in allowed_origins.split(",") if origin.strip()],
    allow_credentials=True,
    allow_headers=["Content-Type", "X-Admin-API-Key", "Authorization"],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    return response

static_dir = Path(__file__).resolve().parent / "static"
(static_dir / "uploads").mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

app.include_router(api_router, prefix="/api/v1")

def _content_counts() -> dict:
    """Conteos de contenido para verificar qué base está usando la API."""
    try:
        factory = get_active_session_factory()
        with factory() as count_db:
            return {
                "portfolio_sections": count_db.query(PortfolioSection).count(),
                "contents": count_db.query(Content).count(),
            }
    except Exception:
        return {}


@app.get("/")
def root():
    return {
        "name": "Blog Dev CMS API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health",
        "api": "/api/v1",
    }


@app.get("/health")
def health():
    db_info = try_init_database(force_probe=True)
    return {
        "status": "ok",
        **db_info,
        "counts": _content_counts(),
        "admin_configured": bool(settings.admin_api_key),
    }


@app.get("/sitemap.xml", response_class=Response)
def sitemap(db: Session = Depends(get_db)):
    posts = db.query(Content).filter(Content.status == "published").order_by(Content.updated_at.desc()).all()
    base = settings.site_url.rstrip("/")
    urls = [f"{base}/", f"{base}/#/blog"]
    urls.extend(f"{base}/#/blog/{post.slug}" for post in posts)
    body = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
    body += "".join(f"<url><loc>{url}</loc></url>" for url in urls)
    body += "</urlset>"
    return Response(content=body, media_type="application/xml")
