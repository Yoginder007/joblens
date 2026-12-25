"""
FastAPI application factory.

On Postgres the schema belongs to Alembic (run ``alembic upgrade head`` before
serving); only a local SQLite file gets its tables at start-up.
"""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import configure_logging
from app.core.middleware import SecurityHeadersMiddleware, ServerErrorMiddleware

logger = logging.getLogger(__name__)

# Largest request the API reads. The few endpoints that need more say so themselves.
MAX_BODY_BYTES = 1024 * 1024


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging()
    logger.info("Starting %s v%s (%s)", settings.APP_NAME, settings.APP_VERSION, settings.ENVIRONMENT)
    if settings.RENDER and settings.email_enabled and settings.SMTP_PORT in (25, 465, 587):
        logger.warning("Render's free plan blocks mail port %s, use SMTP_PORT=2525", settings.SMTP_PORT)
    if settings.is_sqlite:
        # Local dev: no Alembic — create the schema directly.
        from app.core.database import init_db

        init_db()
        logger.info("SQLite schema ensured (local dev)")
    if settings.CELERY_TASK_ALWAYS_EAGER:  # there is no worker, so this process does its work
        from app.domains.ingestion.service import catch_up

        threading.Thread(target=catch_up, name="catch-up", daemon=True).start()
    yield
    logger.info("Shutting down %s", settings.APP_NAME)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        lifespan=lifespan,
        max_body_size=MAX_BODY_BYTES,
    )

    # The last one added runs first, so CORS also covers what the others answer.
    app.add_middleware(ServerErrorMiddleware)
    app.add_middleware(SecurityHeadersMiddleware, https_only=settings.ENVIRONMENT != "local")
    # Job lists with descriptions are the largest thing on the wire.
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
        max_age=7200,
    )

    register_exception_handlers(app)

    from app.domains.candidates.router import auth_router
    from app.domains.candidates.router import router as candidates_router
    from app.domains.health.router import router as health_router
    from app.domains.ingestion.router import admin_router
    from app.domains.ingestion.router import router as portals_router
    from app.domains.jobs.router import router as jobs_router
    from app.domains.matching.router import router as matching_router
    from app.domains.resumes.router import router as resumes_router
    from app.domains.subscriptions.router import router as subscriptions_router

    for r in (
        health_router,
        auth_router,
        candidates_router,
        resumes_router,
        jobs_router,
        matching_router,
        subscriptions_router,
        portals_router,
        admin_router,
    ):
        app.include_router(r)

    return app


app = create_app()
