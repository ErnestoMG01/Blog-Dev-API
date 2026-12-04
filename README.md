# Blog-Dev-API

API CMS del proyecto **Blog-Dev**: un backend FastAPI con SQLAlchemy para gestionar publicaciones, landings del portafolio, mensajes de contacto, usuarios y métricas.

- **API en producción:** <https://blog-dev-j5x6.onrender.com>
- **Aplicación web:** <https://ernestomg01.github.io/Blog-Dev/>
- **Repositorio web:** <https://github.com/ErnestoMG01/Blog-Dev>

## Stack

- Python 3.12+ / FastAPI
- SQLAlchemy 2 + Pydantic 2
- PostgreSQL en Supabase (producción)
- SQLite (desarrollo local y respaldo automático)
- JWT HMAC-SHA256 + API key de administrador
- Render para el despliegue de la API

## Estructura

```text
app/
  api/v1/endpoints/   # posts, drafts, portfolio, metrics, auth, assets
  core/               # configuración, base de datos y seguridad
  models/             # tablas SQLAlchemy
  schemas/            # contratos Pydantic
  services/           # semillas del portafolio
  static/uploads/     # imágenes subidas (no se versiona)
requirements.txt
```

## Endpoints principales

| Método | Ruta | Descripción |
| --- | --- | --- |
| GET | `/health` | Estado de la API y de la conexión a la base |
| GET | `/api/v1/posts` | Publicaciones publicadas |
| GET | `/api/v1/posts/{slug}` | Detalle de una publicación |
| POST | `/api/v1/posts/{slug}/view` | Registra una vista (pública o del propietario) |
| GET | `/api/v1/portfolio?page_slug=main` | Contenido público de una landing |
| POST | `/api/v1/portfolio/view?page_slug=main` | Registra una visita de landing |
| GET | `/api/v1/metrics?exclude_owner=true` | Métricas del Studio (requiere admin) |
| POST | `/api/v1/auth/login` | Inicia sesión y devuelve el JWT |
| POST | `/api/v1/assets/upload` | Sube imágenes para el CMS |

Las rutas administrativas aceptan `Authorization: Bearer <JWT>` o `X-Admin-API-Key`.

## Vistas públicas y vistas del propietario

- Las visitas anónimas incrementan los contadores públicos (`contents.views` y `site_metrics`).
- Si la petición incluye un JWT de administrador válido, la visita se guarda aparte en `content_owner_views` (blog) o en claves `landing_owner_views` (landings).
- `GET /api/v1/metrics` devuelve siempre `*_public`, `*_owner` y `*_total`. Con `?exclude_owner=true` los campos de conveniencia (`views`, `landing_views`, `visits`) ya vienen sin las visitas propias.
- Las visitas propias anteriores a esta versión no se pueden separar: quedaron dentro del acumulado histórico.

## Variables de entorno

Copia `.env.example` a `.env` y ajusta los valores.

| Variable | Descripción |
| --- | --- |
| `DATABASE_URL` | URL principal. `postgresql://...` (Supabase) o `sqlite:///./blog_dev.db` |
| `SUPABASE_DB_URL` | Alternativa a `DATABASE_URL` para la cadena de Supabase |
| `DATABASE_FALLBACK_URL` | Base SQLite usada si la principal no responde |
| `ADMIN_API_KEY` | Clave del panel y contraseña de login |
| `JWT_SECRET` | Secreto para firmar los JWT (si falta se usa `ADMIN_API_KEY`) |
| `JWT_EXPIRATION_MINUTES` | Duración del token (por defecto 60) |
| `ALLOWED_ORIGINS` / `CORS_ORIGINS` | Orígenes permitidos, separados por coma |
| `SITE_URL` | URL pública usada por el sitemap |
| `DATABASE_PROBE_SECONDS` | Intervalo de reintento de la base principal (por defecto 60) |
| `DATABASE_CONNECT_TIMEOUT` | Timeout de conexión PostgreSQL en segundos |

## Ejecución local

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload --port 8000
```

La documentación interactiva queda en <http://127.0.0.1:8000/docs>.

## Conexión a Supabase

1. En Supabase abre **Project Settings → Database → Connection pooling**.
2. Usa la cadena del **Connection Pooler** (IPv4), no la conexión directa, para evitar problemas de red en Render.
3. Formato recomendado:

   ```text
   postgresql://postgres.<project-ref>:<password>@aws-0-<region>.pooler.supabase.com:6543/postgres
   ```

4. Codifica los caracteres especiales de la contraseña (`@` → `%40`, `#` → `%23`, etc.).
5. La API agrega `sslmode=require` automáticamente para hosts de Supabase y normaliza el driver a `psycopg` (v3).

### Diagnóstico

`GET /health` devuelve:

```json
{
  "status": "ok",
  "database": "connected",
  "primary_error": null,
  "primary_error_detail": null,
  "primary_error_hint": null,
  "database_target": "postgresql://aws-0-....pooler.supabase.com:6543/postgres"
}
```

Si `database` es `fallback_sqlite`, revisa `primary_error_detail` y `primary_error_hint`. Los casos más comunes son:

- `tenant/user ... not found`: el project ref no existe, el proyecto está pausado o fue eliminado. Reactívalo o restáuralo en Supabase.
- `password authentication failed`: contraseña incorrecta o caracteres sin codificar.
- `getaddrinfo` / `ENOTFOUND`: host incorrecto o falta usar el pooler IPv4.
- `timeout`: proyecto pausado, firewall o URL incorrecta.

## Despliegue en Render

Configuración del servicio:

- **Build Command:** `pip install -r requirements.txt`
- **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
- **Health Check Path:** `/health`
- **Root Directory:** vacío (la API vive en la raíz de este repositorio)

Agrega las mismas variables de entorno que en `.env`.

> **Importante:** si la API queda en `fallback_sqlite`, la base SQLite es efímera y los datos se pierden al reiniciar el servicio. Para persistencia real usa Supabase o adjunta un disco persistente en Render y apunta `DATABASE_FALLBACK_URL` a ese disco.

## Licencia

© 2026 Ernesto Montes — Todos los derechos reservados.
