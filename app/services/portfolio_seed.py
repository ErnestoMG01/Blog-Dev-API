from copy import deepcopy
import hashlib
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.portfolio import AdminUser, PortfolioSection, PortfolioTheme, SiteMetric

DEFAULT_PALETTE: dict[str, str] = {
    "charcoal": "#181a1e",
    "surface": "#262930",
    "cream": "#f8f3ec",
    "paper": "#e9ddc6",
    "ink": "#172124",
    "teal": "#173e46",
    "sky": "#74958b",
    "coral": "#d45e37",
    "lemon": "#dcae44",
    "green": "#2bbf5d",
    "azure": "#1283eb",
    "purple": "#7b61ff",
}

DEFAULT_SITE_META: dict = {
    "monogram": "EM",
    "brand_name": "ERNESTO MONTES",
    "role_subtitle": "Estudiante de Ingeniería de Software / Desarrollador",
    "location": "Chiapas, México",
    "author_image": "2f3c7.png",
    "github_url": "https://github.com/ErnestoMG01?tab=repositories",
    "email": "mg.ernesto.ids@gmail.com",
    "copyright": "© 2026 Ernesto Montes — Todos los derechos reservados.",
    "managed_landings": [
        {
            "id": "main",
            "name": "Portafolio Principal",
            "path": "/",
            "visits": 4820,
            "uniqueVisitors": 3640,
            "avgRetentionMin": 4.8,
            "color": "#FF5E54",
        },
        {
            "id": "laboratorio-ia",
            "name": "Landing Proyectos & IA",
            "path": "/p/laboratorio-ia",
            "visits": 2190,
            "uniqueVisitors": 1710,
            "avgRetentionMin": 5.4,
            "color": "#2BBF5D",
        },
        {
            "id": "servicios-software",
            "name": "Plantilla Servicios Dev",
            "path": "/p/servicios-software",
            "visits": 1390,
            "uniqueVisitors": 1085,
            "avgRetentionMin": 3.9,
            "color": "#1283EB",
        },
    ],
}

DEFAULT_SECTIONS: list[dict] = [
    {
        "page_slug": "main",
        "section_key": "top",
        "section_type": "hero",
        "nav_label": "Inicio",
        "title": "Presentación Principal",
        "order_index": 0,
        "is_visible": True,
        "style_override": {"accent": "#d45e37"},
        "content_data": {
            "eyebrow": "ESTUDIANTE DE INGENIERÍA / DESARROLLADOR",
            "description": "Hola, soy Ernesto Montes. Construyo software funcional, interfaces con identidad y documento lo que aprendo en el camino desde Chiapas, México.",
            "items": [],
        },
    },
    {
        "page_slug": "main",
        "section_key": "about",
        "section_type": "about",
        "nav_label": "Sobre mí",
        "title": "¿Quién soy?",
        "order_index": 1,
        "is_visible": True,
        "style_override": {"accent": "#dcae44"},
        "content_data": {
            "eyebrow": "UN RETRATO EN PROCESO",
            "description": "Soy estudiante de ingeniería de software. Disfruto construir sistemas útiles, entender cómo funciona la tecnología por dentro y compartir el proceso en público.",
            "items": [
                {
                    "id": "fact-1",
                    "title": "Desarrollo Web Full-Stack",
                    "meta": "APRENDIENDO AHORA",
                    "description": "Construcción de aplicaciones con React, TypeScript, FastAPI y bases de datos relacionales en la nube.",
                    "progress": 88,
                },
                {
                    "id": "fact-2",
                    "title": "Arquitectura de Software",
                    "meta": "ME INTERESA",
                    "description": "Diseño modular, contratos de API claros, seguridad JWT y patrones limpios.",
                    "progress": 82,
                },
                {
                    "id": "fact-3",
                    "title": "IA + Ciencia de Datos",
                    "meta": "EXPLORANDO",
                    "description": "Automatización, análisis estadístico con Python, Pandas, SciPy y visualización interactiva.",
                    "progress": 78,
                },
            ],
        },
    },
    {
        "page_slug": "main",
        "section_key": "tools",
        "section_type": "tools",
        "nav_label": "Herramientas",
        "title": "Herramientas que uso",
        "order_index": 2,
        "is_visible": True,
        "style_override": {"accent": "#2bbf5d"},
        "content_data": {
            "eyebrow": "LA CAJA DE HERRAMIENTAS DIARIA",
            "description": "Las tecnologías con las que diseño, programo y despliego proyectos.",
            "items": [
                {
                    "id": "tool-1",
                    "title": "React & TypeScript",
                    "meta": "Frontend",
                    "description": "Interfaces modulares, hooks personalizados, SPA routing y tipado estricto.",
                    "progress": 90,
                },
                {
                    "id": "tool-2",
                    "title": "Python, Pandas & SciPy",
                    "meta": "Datos & IA",
                    "description": "Análisis estadístico, scripts de automatización y paneles con Streamlit.",
                    "progress": 86,
                },
                {
                    "id": "tool-3",
                    "title": "FastAPI & PostgreSQL",
                    "meta": "Backend",
                    "description": "APIs RESTful autenticadas con JWT, SQLAlchemy ORM y despliegue en Render + Supabase.",
                    "progress": 85,
                },
                {
                    "id": "tool-4",
                    "title": "Tailwind CSS & Figma",
                    "meta": "Frontend",
                    "description": "Sistemas de diseño responsivos, animaciones 2D editoriales y prototipado visual.",
                    "progress": 88,
                },
                {
                    "id": "tool-5",
                    "title": "Git, GitHub & CI/CD",
                    "meta": "Backend",
                    "description": "Flujos de control de versiones y despliegue automatizado con GitHub Actions.",
                    "progress": 84,
                },
                {
                    "id": "tool-6",
                    "title": "Node.js & SQL",
                    "meta": "Datos & IA",
                    "description": "Modelado de datos, consultas optimizadas y servicios web.",
                    "progress": 80,
                },
            ],
        },
    },
    {
        "page_slug": "main",
        "section_key": "projects",
        "section_type": "projects",
        "nav_label": "Proyectos",
        "title": "Cosas que he creado",
        "order_index": 3,
        "is_visible": True,
        "style_override": {"accent": "#d45e37"},
        "content_data": {
            "eyebrow": "TRABAJO SELECCIONADO / 2024—2026",
            "description": "Proyectos reales con código conectado a mis repositorios de GitHub.",
            "items": [
                {
                    "id": "proj-1",
                    "title": "ANALIZADOR ESTADÍSTICO",
                    "meta": "PYTHON / STREAMLIT / PANDAS / SCIPY",
                    "description": "Aplicación interactiva de análisis estadístico que convierte datos complejos en historias visuales fáciles de interpretar.",
                    "progress": 94,
                    "subtitle": "https://github.com/ErnestoMG01?tab=repositories",
                    "media_url": "assets/temp-proj-stats.jpg",
                    "media_type": "image",
                },
                {
                    "id": "proj-2",
                    "title": "AGRODATA",
                    "meta": "REACT / NODE.JS / REST API",
                    "description": "Plataforma dirigida a agrónomos para llevar registro estructurado de cultivos, parcelas y seguimiento de clientes.",
                    "progress": 88,
                    "subtitle": "https://github.com/ErnestoMG01?tab=repositories",
                    "media_url": "assets/temp-proj-agrodata.jpg",
                    "media_type": "image",
                },
                {
                    "id": "proj-3",
                    "title": "NÓMINA RELOJ CHECADOR",
                    "meta": "PYTHON / AUTOMATIZACIÓN / DATOS",
                    "description": "Formateador y procesador automatizado de registros de asistencia para agilizar el cálculo de nómina.",
                    "progress": 92,
                    "subtitle": "https://github.com/ErnestoMG01/Nomina-RelojChecador",
                    "media_url": "assets/temp-proj-nomina.jpg",
                    "media_type": "image",
                },
            ],
        },
    },
    {
        "page_slug": "main",
        "section_key": "events",
        "section_type": "events",
        "nav_label": "Eventos",
        "title": "Eventos y Trayectoria",
        "order_index": 4,
        "is_visible": True,
        "style_override": {"accent": "#1283eb"},
        "content_data": {
            "eyebrow": "AGENDA / ENCUENTROS / COMUNIDAD",
            "description": "Espacios para aprender en público, compartir procesos y colaborar con otros desarrolladores.",
            "items": [
                {
                    "id": "ev-1",
                    "title": "Dev Meetup: Construir para aprender",
                    "meta": "18 ABR 2026 · CHIAPAS / PRESENCIAL",
                    "description": "Conversaciones técnicas, revisión de arquitectura y demostración de proyectos estudiantiles en proceso.",
                    "progress": 100,
                },
                {
                    "id": "ev-2",
                    "title": "Semana de Ingeniería de Software UP",
                    "meta": "09 MAY 2026 · CAMPUS UNIVERSITARIO",
                    "description": "Jornada académica dedicada a compartir experimentos de desarrollo web, APIs y bases de datos en la nube.",
                    "progress": 90,
                },
                {
                    "id": "ev-3",
                    "title": "Sesión abierta de Laboratorio & Código",
                    "meta": "21 JUN 2026 · EN LÍNEA / 18:30 H",
                    "description": "Presentación en vivo de prototipos Full-Stack, despliegue continuo y lecciones aprendidas.",
                    "progress": 85,
                },
            ],
        },
    },
    {
        "page_slug": "main",
        "section_key": "certifications",
        "section_type": "certifications",
        "nav_label": None,
        "title": "Certificaciones",
        "order_index": 5,
        "is_visible": True,
        "style_override": {"accent": "#dcae44"},
        "content_data": {
            "eyebrow": "FORMACIÓN CONTINUA / CREDENCIALES",
            "description": "Evidencias verificadas de una ruta de aprendizaje constante.",
            "items": [
                {
                    "id": "cert-1",
                    "title": "Python para Análisis de Datos",
                    "meta": "RUTA DE DATOS · EMITIDO 2025",
                    "description": "Procesamiento de estructuras de datos, visualización estadística y automatización con Python.",
                    "progress": 100,
                },
                {
                    "id": "cert-2",
                    "title": "Fundamentos de Desarrollo Web Full-Stack",
                    "meta": "DESARROLLO WEB · EMITIDO 2025",
                    "description": "Arquitectura cliente-servidor, componentes modernos en React, consumo de APIs REST y diseño responsivo.",
                    "progress": 100,
                },
                {
                    "id": "cert-3",
                    "title": "Git, GitHub y Flujos Colaborativos",
                    "meta": "CONTROL DE VERSIONES · EMITIDO 2026",
                    "description": "Gestión de ramas, pull requests, resolución de conflictos y despliegue automatizado con GitHub Pages.",
                    "progress": 100,
                },
            ],
        },
    },
    {
        "page_slug": "main",
        "section_key": "journal",
        "section_type": "blog",
        "nav_label": "Bitácora",
        "title": "Desde la Bitácora Dev",
        "order_index": 6,
        "is_visible": True,
        "style_override": {"accent": "#d45e37"},
        "content_data": {
            "eyebrow": "NOTAS DE INGENIERÍA EN PÚBLICO",
            "description": "Artículos técnicos, decisiones de arquitectura y experimentos documentados mientras construyo software.",
            "items": [
                {
                    "id": "b-1",
                    "title": "Entender los contratos de una API moderna",
                    "meta": "ARQUITECTURA / 8 MIN",
                    "description": "Autenticación JWT, cabeceras, validación con Pydantic y comunicación segura entre frontend y backend.",
                    "progress": 90,
                },
                {
                    "id": "b-2",
                    "title": "Scripts pequeños en Python, gran impacto",
                    "meta": "PYTHON / 5 MIN",
                    "description": "Cómo pequeñas automatizaciones transformaron mi flujo de trabajo repetitivo.",
                    "progress": 85,
                },
                {
                    "id": "b-3",
                    "title": "Diseñar la arquitectura antes de programar",
                    "meta": "INGENIERÍA / 7 MIN",
                    "description": "Decisiones, modelos de datos y bocetos técnicos que ahorran horas de refactorización.",
                    "progress": 80,
                },
            ],
        },
    },
    {
        "page_slug": "main",
        "section_key": "contact",
        "section_type": "contact",
        "nav_label": "Contacto",
        "title": "Construyamos algo",
        "order_index": 7,
        "is_visible": True,
        "style_override": {"accent": "#dcae44"},
        "content_data": {
            "eyebrow": "¿construimos algo?",
            "description": "¿Tienes un proyecto, una vacante o una idea técnica? Envíame un mensaje seguro, escríbeme a mg.ernesto.ids@gmail.com o revisa mis repositorios en GitHub.",
            "items": [],
        },
    },
]


def hash_password(password: str) -> str:
    salt = "blog_dev_cms_salt_v1"
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return dk.hex()


def ensure_portfolio_seeded(db: Session) -> PortfolioTheme:
    theme = db.query(PortfolioTheme).order_by(PortfolioTheme.id.asc()).first()
    changed = False

    if not theme:
        theme = PortfolioTheme(
            palette=deepcopy(DEFAULT_PALETTE),
            site_meta=deepcopy(DEFAULT_SITE_META),
        )
        db.add(theme)
        changed = True

    section_count = db.query(PortfolioSection.id).count()
    if section_count == 0:
        for item in DEFAULT_SECTIONS:
            db.add(
                PortfolioSection(
                    page_slug=item.get("page_slug", "main"),
                    section_key=item["section_key"],
                    section_type=item["section_type"],
                    nav_label=item["nav_label"],
                    title=item["title"],
                    order_index=item["order_index"],
                    is_visible=item["is_visible"],
                    style_override=deepcopy(item["style_override"]),
                    content_data=deepcopy(item["content_data"]),
                )
            )
        changed = True

    else:
        proj_defaults = {
            "proj-1": "assets/temp-proj-stats.jpg",
            "proj-2": "assets/temp-proj-agrodata.jpg",
            "proj-3": "assets/temp-proj-nomina.jpg",
        }
        proj_section = (
            db.query(PortfolioSection)
            .filter(PortfolioSection.section_key == "projects")
            .first()
        )
        if proj_section and isinstance(proj_section.content_data, dict):
            updated_data = deepcopy(proj_section.content_data)
            items = updated_data.get("items") or []
            patched = False
            for item in items:
                if isinstance(item, dict) and not item.get("media_url") and item.get("id") in proj_defaults:
                    item["media_url"] = proj_defaults[item["id"]]
                    item["media_type"] = "image"
                    patched = True
            if patched:
                proj_section.content_data = updated_data
                changed = True

    landing_metric = db.query(SiteMetric).filter(SiteMetric.metric_key == "landing_views").first()
    if not landing_metric:
        db.add(SiteMetric(metric_key="landing_views", count=142))
        changed = True

    admin_count = db.query(AdminUser.id).count()
    if admin_count == 0:
        db.add(
            AdminUser(
                name="Ernesto Montes",
                email="mg.ernesto.ids@gmail.com",
                role="admin",
                password_hash=hash_password(settings.admin_api_key) if settings.admin_api_key else "",
                active=True,
            )
        )
        changed = True

    if changed:
        db.commit()
        db.refresh(theme)

    return theme
