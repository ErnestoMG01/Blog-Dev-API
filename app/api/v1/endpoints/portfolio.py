from copy import deepcopy
from datetime import datetime, timedelta, timezone
import hashlib
import re
import uuid

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import is_admin_request, require_admin_api_key
from app.models.portfolio import (
    AdminUser,
    ContactMessage,
    PortfolioSection,
    PortfolioTheme,
    SiteMetric,
)
from app.schemas.portfolio import (
    AdminUserCreate,
    AdminUserOut,
    ContactMessageCreate,
    ContactMessageOut,
    PortfolioPayloadOut,
    PortfolioSectionCreate,
    PortfolioSectionOut,
    PortfolioSectionUpdate,
    PortfolioThemeOut,
    PortfolioThemeUpdate,
    ReorderSectionsRequest,
)
from app.services.portfolio_seed import DEFAULT_PALETTE, ensure_portfolio_seeded, hash_password

router = APIRouter()


def _slugify_key(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug[:60] or f"section-{uuid.uuid4().hex[:6]}"


def _unique_section_key(db: Session, requested: str | None, fallback_title: str) -> str:
    base = _slugify_key(requested or fallback_title)
    candidate = base
    suffix = 2
    while db.query(PortfolioSection.id).filter(PortfolioSection.section_key == candidate).first():
        candidate = f"{base}-{suffix}"
        suffix += 1
    return candidate


@router.get("", response_model=PortfolioPayloadOut)
def get_public_portfolio(
    page_slug: str = Query(default="main", max_length=80),
    db: Session = Depends(get_db),
):
    theme = ensure_portfolio_seeded(db)
    query = db.query(PortfolioSection).filter(PortfolioSection.is_visible.is_(True))
    page_sections = (
        query.filter(PortfolioSection.page_slug == page_slug)
        .order_by(PortfolioSection.order_index.asc(), PortfolioSection.id.asc())
        .all()
    )
    if not page_sections and page_slug != "main":
        page_sections = (
            query.filter(PortfolioSection.page_slug == "main")
            .order_by(PortfolioSection.order_index.asc(), PortfolioSection.id.asc())
            .all()
        )
    return {"theme": theme, "sections": page_sections}


@router.post("/view")
def register_landing_view(
    page_slug: str = Query(default="main", max_length=80),
    x_admin_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    ensure_portfolio_seeded(db)
    slug = _slugify_key(page_slug or "main")
    owner_view = is_admin_request(x_admin_api_key, authorization)
    prefix = "landing_owner_views" if owner_view else "landing_views"

    total_metric = db.query(SiteMetric).filter(SiteMetric.metric_key == prefix).first()
    if not total_metric:
        total_metric = SiteMetric(metric_key=prefix, count=0)
        db.add(total_metric)
        db.flush()
    total_metric.count = (total_metric.count or 0) + 1

    page_key = f"{prefix}:{slug}"
    page_metric = db.query(SiteMetric).filter(SiteMetric.metric_key == page_key).first()
    if not page_metric:
        initial = 0
        if not owner_view and slug == "main":
            # El histórico anterior se registró sin slug: pertenece a la landing principal.
            initial = max(0, (total_metric.count or 0) - 1)
        page_metric = SiteMetric(metric_key=page_key, count=initial + 1)
        db.add(page_metric)
    else:
        page_metric.count = (page_metric.count or 0) + 1

    db.commit()
    db.refresh(total_metric)
    db.refresh(page_metric)

    public_total = (
        db.query(SiteMetric).filter(SiteMetric.metric_key == "landing_views").first()
    )
    owner_total = (
        db.query(SiteMetric).filter(SiteMetric.metric_key == "landing_owner_views").first()
    )
    return {
        "landing_views": public_total.count if public_total else 0,
        "landing_views_public": public_total.count if public_total else 0,
        "landing_views_owner": owner_total.count if owner_total else 0,
        "landing_views_page": page_metric.count,
        "page_slug": slug,
        "owner_view": owner_view,
    }


@router.get("/admin", response_model=PortfolioPayloadOut, dependencies=[Depends(require_admin_api_key)])
def get_admin_portfolio(
    page_slug: str | None = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
):
    theme = ensure_portfolio_seeded(db)
    query = db.query(PortfolioSection)
    if page_slug:
        query = query.filter(PortfolioSection.page_slug == page_slug)
    sections = query.order_by(PortfolioSection.order_index.asc(), PortfolioSection.id.asc()).all()
    return {"theme": theme, "sections": sections}


@router.put("/theme", response_model=PortfolioThemeOut, dependencies=[Depends(require_admin_api_key)])
def update_portfolio_theme(payload: PortfolioThemeUpdate, db: Session = Depends(get_db)):
    theme = ensure_portfolio_seeded(db)
    if payload.palette is not None:
        theme.palette = {**DEFAULT_PALETTE, **(theme.palette or {}), **payload.palette}
    if payload.site_meta is not None:
        theme.site_meta = {**(theme.site_meta or {}), **payload.site_meta}
    db.commit()
    db.refresh(theme)
    return theme


@router.post("/theme/reset", response_model=PortfolioThemeOut, dependencies=[Depends(require_admin_api_key)])
def reset_portfolio_theme(db: Session = Depends(get_db)):
    theme = ensure_portfolio_seeded(db)
    theme.palette = deepcopy(DEFAULT_PALETTE)
    db.commit()
    db.refresh(theme)
    return theme


@router.post(
    "/sections",
    response_model=PortfolioSectionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_api_key)],
)
def create_portfolio_section(payload: PortfolioSectionCreate, db: Session = Depends(get_db)):
    ensure_portfolio_seeded(db)
    max_order = db.query(func.max(PortfolioSection.order_index)).scalar()
    next_order = (max_order + 1) if max_order is not None else 0

    section = PortfolioSection(
        page_slug=payload.page_slug or "main",
        section_key=_unique_section_key(db, payload.section_key, payload.title),
        section_type=payload.section_type,
        nav_label=payload.nav_label,
        title=payload.title.strip(),
        order_index=next_order,
        is_visible=payload.is_visible,
        style_override=payload.style_override.model_dump(exclude_none=True),
        content_data=deepcopy(payload.content_data),
    )
    db.add(section)
    db.commit()
    db.refresh(section)
    return section


@router.post(
    "/sections/{section_id}/duplicate",
    response_model=PortfolioSectionOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_api_key)],
)
def duplicate_portfolio_section(
    section_id: int,
    target_page_slug: str | None = Query(default=None, max_length=80),
    db: Session = Depends(get_db),
):
    ensure_portfolio_seeded(db)
    source = db.query(PortfolioSection).filter(PortfolioSection.id == section_id).first()
    if not source:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sección no encontrada")

    max_order = db.query(func.max(PortfolioSection.order_index)).scalar()
    next_order = (max_order + 1) if max_order is not None else 0
    copy_title = f"{source.title} (Copia)"

    cloned = PortfolioSection(
        page_slug=target_page_slug or source.page_slug or "main",
        section_key=_unique_section_key(db, f"{source.section_key}-copy", copy_title),
        section_type="custom" if source.section_type == "hero" else source.section_type,
        nav_label=source.nav_label,
        title=copy_title,
        order_index=next_order,
        is_visible=True,
        style_override=deepcopy(source.style_override or {}),
        content_data=deepcopy(source.content_data or {}),
    )
    db.add(cloned)
    db.commit()
    db.refresh(cloned)
    return cloned


@router.put("/sections/reorder", response_model=list[PortfolioSectionOut], dependencies=[Depends(require_admin_api_key)])
def reorder_portfolio_sections(payload: ReorderSectionsRequest, db: Session = Depends(get_db)):
    ensure_portfolio_seeded(db)
    sections = db.query(PortfolioSection).all()
    by_id = {section.id: section for section in sections}

    order_cursor = 0
    seen: set[int] = set()
    for section_id in payload.ordered_ids:
        if section_id in by_id and section_id not in seen:
            by_id[section_id].order_index = order_cursor
            seen.add(section_id)
            order_cursor += 1

    for section in sorted(sections, key=lambda item: (item.order_index, item.id)):
        if section.id not in seen:
            section.order_index = order_cursor
            order_cursor += 1

    db.commit()
    return (
        db.query(PortfolioSection)
        .order_by(PortfolioSection.order_index.asc(), PortfolioSection.id.asc())
        .all()
    )


@router.patch(
    "/sections/{section_id}",
    response_model=PortfolioSectionOut,
    dependencies=[Depends(require_admin_api_key)],
)
def update_portfolio_section(
    section_id: int,
    payload: PortfolioSectionUpdate,
    db: Session = Depends(get_db),
):
    ensure_portfolio_seeded(db)
    section = db.query(PortfolioSection).filter(PortfolioSection.id == section_id).first()
    if not section:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sección no encontrada")

    data = payload.model_dump(exclude_unset=True)
    if "page_slug" in data and data["page_slug"]:
        section.page_slug = data["page_slug"].strip()
    if "title" in data and data["title"] is not None:
        section.title = data["title"].strip()
    if "nav_label" in data:
        section.nav_label = data["nav_label"]
    if "order_index" in data and data["order_index"] is not None:
        section.order_index = data["order_index"]
    if "is_visible" in data and data["is_visible"] is not None:
        section.is_visible = data["is_visible"]
    if "style_override" in data and payload.style_override is not None:
        section.style_override = payload.style_override.model_dump(exclude_none=True)
    if "content_data" in data and data["content_data"] is not None:
        section.content_data = deepcopy(data["content_data"])

    db.commit()
    db.refresh(section)
    return section


@router.delete(
    "/sections/{section_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_admin_api_key)],
)
def delete_portfolio_section(section_id: int, db: Session = Depends(get_db)):
    ensure_portfolio_seeded(db)
    section = db.query(PortfolioSection).filter(PortfolioSection.id == section_id).first()
    if not section:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Sección no encontrada")

    db.delete(section)
    db.flush()

    remaining = (
        db.query(PortfolioSection)
        .order_by(PortfolioSection.order_index.asc(), PortfolioSection.id.asc())
        .all()
    )
    for index, item in enumerate(remaining):
        item.order_index = index

    db.commit()
    return None


@router.post(
    "/contact",
    response_model=ContactMessageOut,
    status_code=status.HTTP_201_CREATED,
)
def submit_contact_message(
    payload: ContactMessageCreate,
    request: Request,
    db: Session = Depends(get_db),
):
    # Honeypot anti-bot verification
    if payload.website.strip():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Solicitud rechazada por filtro anti-spam")

    client_ip = request.client.host if request.client else "unknown"
    ip_hash = hashlib.sha256(client_ip.encode("utf-8")).hexdigest()[:32]

    # Simple rate limit: max 5 messages per IP in the last 10 minutes
    window_start = datetime.now(timezone.utc) - timedelta(minutes=10)
    recent_count = (
        db.query(func.count(ContactMessage.id))
        .filter(ContactMessage.ip_hash == ip_hash, ContactMessage.created_at >= window_start)
        .scalar()
        or 0
    )
    if recent_count >= 5:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Has enviado demasiados mensajes recientemente. Intenta más tarde.",
        )

    clean_msg = re.sub(r"[<>]", "", payload.message.strip())
    record = ContactMessage(
        sender_name=re.sub(r"[<>]", "", payload.sender_name.strip()),
        sender_email=payload.sender_email,
        subject=re.sub(r"[<>]", "", payload.subject.strip()),
        message=clean_msg,
        status="received",
        ip_hash=ip_hash,
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get(
    "/contact",
    response_model=list[ContactMessageOut],
    dependencies=[Depends(require_admin_api_key)],
)
def list_contact_messages(db: Session = Depends(get_db)):
    return (
        db.query(ContactMessage)
        .order_by(ContactMessage.created_at.desc())
        .limit(50)
        .all()
    )


@router.get(
    "/users",
    response_model=list[AdminUserOut],
    dependencies=[Depends(require_admin_api_key)],
)
def list_admin_users(db: Session = Depends(get_db)):
    ensure_portfolio_seeded(db)
    return db.query(AdminUser).order_by(AdminUser.id.asc()).all()


@router.post(
    "/users",
    response_model=AdminUserOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_admin_api_key)],
)
def create_admin_user(payload: AdminUserCreate, db: Session = Depends(get_db)):
    ensure_portfolio_seeded(db)
    existing = db.query(AdminUser).filter(AdminUser.email == payload.email).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Ese correo ya está registrado")

    user = AdminUser(
        name=payload.name.strip(),
        email=payload.email,
        role=payload.role,
        password_hash=hash_password(payload.password),
        active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user
