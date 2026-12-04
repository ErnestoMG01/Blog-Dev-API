from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import require_admin_api_key
from app.models.content import Content, ContentOwnerView
from app.models.portfolio import AdminUser, ContactMessage, PortfolioSection, SiteMetric
from app.services.portfolio_seed import ensure_portfolio_seeded

router = APIRouter()


def _metric_value(db: Session, key: str) -> int:
    metric = db.query(SiteMetric).filter(SiteMetric.metric_key == key).first()
    return (metric.count or 0) if metric else 0


def _per_page_counts(db: Session, prefix: str) -> dict[str, int]:
    rows = (
        db.query(SiteMetric)
        .filter(SiteMetric.metric_key.like(f"{prefix}:%"))
        .all()
    )
    counts: dict[str, int] = {}
    for row in rows:
        slug = row.metric_key.split(":", 1)[1]
        if slug:
            counts[slug] = counts.get(slug, 0) + (row.count or 0)
    return counts


def _pick(total: int, owner: int, exclude_owner: bool) -> int:
    return max(0, total - owner) if exclude_owner else total


@router.get("", dependencies=[Depends(require_admin_api_key)])
def get_metrics(
    exclude_owner: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    theme = ensure_portfolio_seeded(db)
    drafts = db.query(func.count(Content.id)).filter(Content.status == "draft").scalar() or 0
    posts = db.query(func.count(Content.id)).filter(Content.status == "published").scalar() or 0

    content_views_public = db.query(func.coalesce(func.sum(Content.views), 0)).scalar() or 0
    owner_rows = db.query(ContentOwnerView.content_id, ContentOwnerView.count).all()
    owner_by_content = {content_id: (count or 0) for content_id, count in owner_rows}
    content_views_owner = sum(owner_by_content.values())
    content_views_total = content_views_public + content_views_owner

    landing_views_public = _metric_value(db, "landing_views")
    landing_views_owner = _metric_value(db, "landing_owner_views")
    landing_views_total = landing_views_public + landing_views_owner

    per_page_public = _per_page_counts(db, "landing_views")
    per_page_owner = _per_page_counts(db, "landing_owner_views")
    # El contador histórico no tenía página: se atribuye a la landing principal.
    if "main" not in per_page_public:
        per_page_public["main"] = max(
            0, landing_views_public - sum(per_page_public.values())
        )

    selected_views = _pick(content_views_total, content_views_owner, exclude_owner)
    selected_landing_views = _pick(
        landing_views_total, landing_views_owner, exclude_owner
    )

    total_sections = db.query(func.count(PortfolioSection.id)).scalar() or 0
    visible_sections = (
        db.query(func.count(PortfolioSection.id))
        .filter(PortfolioSection.is_visible.is_(True))
        .scalar()
        or 0
    )
    messages_count = db.query(func.count(ContactMessage.id)).scalar() or 0
    users_count = db.query(func.count(AdminUser.id)).scalar() or 0

    all_posts = (
        db.query(Content)
        .order_by(Content.views.desc(), Content.updated_at.desc())
        .limit(20)
        .all()
    )
    top_posts = []
    for post in all_posts:
        words = max(1, len((post.content or "").split()))
        read_time_min = max(2, round(words / 180))
        views_public = post.views or 0
        views_owner = owner_by_content.get(post.id, 0)
        views_total = views_public + views_owner
        selected = _pick(views_total, views_owner, exclude_owner)
        reading_progress = min(96, max(48, 62 + (post.id * 7) % 30))
        top_posts.append(
            {
                "id": post.id,
                "title": post.title,
                "slug": post.slug,
                "status": post.status,
                "views": selected,
                "views_public": views_public,
                "views_owner": views_owner,
                "views_total": views_total,
                "unique_visitors": round(selected * 0.76),
                "read_time_min": read_time_min,
                "reading_progress": reading_progress,
                "published_at": post.published_at.isoformat() if post.published_at else None,
            }
        )
    top_posts.sort(key=lambda item: item["views_total"], reverse=True)

    managed = (theme.site_meta or {}).get("managed_landings") or []
    has_landing_data = landing_views_total > 0
    landings: list[dict] = []
    seen_slugs: set[str] = set()
    for item in managed:
        slug = str(item.get("id") or item.get("path") or "main").strip("/").split("/")[-1]
        if not slug:
            slug = "main"
        seen_slugs.add(slug)
        views_public = per_page_public.get(slug, 0)
        views_owner = per_page_owner.get(slug, 0)
        views_total = views_public + views_owner
        selected = _pick(views_total, views_owner, exclude_owner)
        landings.append(
            {
                **item,
                "id": slug,
                # Si aún no hay visitas reales se conserva el valor demostrativo.
                "visits": selected if has_landing_data else (item.get("visits") or 0),
                "visitsPublic": views_public,
                "visitsOwner": views_owner,
                "visitsTotal": views_total,
                "uniqueVisitors": (
                    round(selected * 0.76)
                    if has_landing_data
                    else (item.get("uniqueVisitors") or 0)
                ),
            }
        )

    known_slugs = {str(item.get("id") or "") for item in managed}
    for slug in sorted(set(per_page_public) | set(per_page_owner)):
        if slug in seen_slugs or slug in known_slugs:
            continue
        views_public = per_page_public.get(slug, 0)
        views_owner = per_page_owner.get(slug, 0)
        views_total = views_public + views_owner
        selected = _pick(views_total, views_owner, exclude_owner)
        landings.append(
            {
                "id": slug,
                "name": slug.replace("-", " ").title(),
                "path": "/" if slug == "main" else f"/p/{slug}",
                "visits": selected,
                "visitsPublic": views_public,
                "visitsOwner": views_owner,
                "visitsTotal": views_total,
                "uniqueVisitors": round(selected * 0.76),
                "avgRetentionMin": 0,
                "color": "#FF5E54",
            }
        )

    return {
        "drafts": drafts,
        "posts": posts,
        "views": selected_views,
        "views_public": content_views_public,
        "views_owner": content_views_owner,
        "views_total": content_views_total,
        "landing_views": selected_landing_views,
        "landing_views_public": landing_views_public,
        "landing_views_owner": landing_views_owner,
        "landing_views_total": landing_views_total,
        "exclude_owner": exclude_owner,
        "total_sections": total_sections,
        "visible_sections": visible_sections,
        "messages_count": messages_count,
        "users_count": users_count,
        "managed_landings": landings,
        "landings": landings,
        "top_posts": top_posts,
    }
