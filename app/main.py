import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path
from uuid import uuid4

from fastapi import FastAPI
from fastapi.responses import JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST

from app.api.v1 import (
    auth,
    books,
    copies,
    favorites,
    fines,
    loans,
    notifications,
    reports,
    reservations,
    settings,
    users,
)
from app.core.config import APP_VERSION
from app.core.database import get_db, seed_demo_data
from app.core.observability import (
    HTTP_REQUEST_DURATION,
    HTTP_REQUESTS,
    configure_logging,
    prometheus_payload,
)
from app.routes import admin
from app.routes import auth as auth_pages
from app.routes import books as book_pages
from app.routes import loans as loan_pages
from app.routes.web import router as web_router

BASE_DIR = Path(__file__).resolve().parents[1]
configure_logging()
logger = logging.getLogger("library_lms.http")


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Выполнить безопасную инициализацию вокруг жизненного цикла приложения."""
    seed_demo_data()
    yield


app = FastAPI(
    title="Library Management System",
    version="2.0.0",
    description="Учебная система управления библиотекой с веб-интерфейсом и REST API",
    lifespan=lifespan,
)


@app.middleware("http")
async def observe_http_requests(request, call_next):
    """Record request metadata without logging query strings or request bodies."""
    started = time.perf_counter()
    request_id = request.headers.get("X-Request-ID", "")
    if not request_id or len(request_id) > 128 or not request_id.isprintable():
        request_id = str(uuid4())
    request.state.request_id = request_id
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        return response
    finally:
        duration = time.perf_counter() - started
        route = request.scope.get("route")
        route_name = getattr(route, "path", "/unmatched")
        method = (
            request.method
            if request.method in {"GET", "POST", "PUT", "PATCH", "DELETE"}
            else "OTHER"
        )
        if route_name != "/metrics":
            HTTP_REQUESTS.labels(method, route_name, str(status_code)).inc()
            HTTP_REQUEST_DURATION.labels(method, route_name).observe(duration)
            logger.info(
                "http_request",
                extra={
                    "event_data": {
                        "message": "http_request",
                        "event": {
                            "action": "http_request",
                            "kind": "event",
                            "category": ["web"],
                            "outcome": "success" if status_code < 500 else "failure",
                            "duration": int(duration * 1_000_000_000),
                        },
                        "http": {
                            "request": {"id": request_id, "method": method},
                            "response": {"status_code": status_code},
                        },
                        "url": {"path": route_name},
                        "duration_ms": round(duration * 1000, 3),
                    }
                },
            )


app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static",
)


# REST API.
api_routers = (
    auth.router,
    users.router,
    books.router,
    copies.router,
    favorites.router,
    loans.router,
    fines.router,
    settings.router,
    notifications.router,
    reports.router,
    reservations.router,
)

for router in api_routers:
    app.include_router(router, prefix="/api/v1")


# Web-страницы.
app.include_router(web_router)
app.include_router(auth_pages.router)
app.include_router(book_pages.router)
app.include_router(loan_pages.router)
app.include_router(admin.router)


@app.get("/health")
def health():
    """Проверить доступность приложения и его PostgreSQL-соединения."""
    try:
        with get_db() as db:
            db.execute("SELECT 1").fetchone()
    except Exception:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "service": "library-lms"},
        )
    return {"status": "ok", "service": "library-lms", "database": "ok"}


@app.get("/api/v1/health")
def api_health():
    """Проверка доступности API."""
    return health()


@app.get("/version")
def version():
    """Вернуть идентификатор образа, работающего в целевой среде."""
    return {"service": "library-lms", "version": APP_VERSION}


@app.get("/metrics", include_in_schema=False)
def metrics():
    """Expose Prometheus metrics for the private monitoring network."""
    return Response(prometheus_payload(), media_type=CONTENT_TYPE_LATEST)


@app.get("/docs-link")
def docs_link():
    return RedirectResponse("/docs")
