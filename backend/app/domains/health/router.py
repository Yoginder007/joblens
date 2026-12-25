import logging

from fastapi import APIRouter, Depends, Response
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import verify_api_key
from app.domains.health import service
from app.domains.health.schemas import CatalogueHealth, Health, Totals

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["Health"])


@router.get("/alive", include_in_schema=False)
@router.head("/alive", include_in_schema=False)
async def alive():
    """For the host, which asks every few seconds. Without the database: that may sleep,
    and restarting this server wouldn't repair it."""
    return {"status": "alive"}


@router.get("/health", response_model=Health)
@router.head("/health", include_in_schema=False)
def health(response: Response, db: Session = Depends(get_db)):
    """503 while the database can't be reached."""
    settings = get_settings()
    try:
        numbers = service.numbers(db).model_dump()
    except SQLAlchemyError as problem:
        logger.warning("The database can't be reached: %s", type(problem).__name__)
        response.status_code, numbers = 503, {}
    return Health(
        status="healthy" if numbers else "degraded", database="connected" if numbers else "unreachable",
        service=settings.APP_NAME, version=settings.APP_VERSION, commit=settings.RENDER_GIT_COMMIT[:7] or None,
        email_alerts=settings.email_enabled, **numbers,
    )


@router.get("/health/totals", response_model=Totals, dependencies=[Depends(verify_api_key)], include_in_schema=False)
def totals(db: Session = Depends(get_db)):
    """How many people use JobLens: for the owner only."""
    return service.totals(db)


@router.get("/health/catalogue", response_model=CatalogueHealth)
@router.head("/health/catalogue", include_in_schema=False)
def catalogue(response: Response, db: Session = Depends(get_db)):
    """200 while the jobs are refreshed, 503 once half of the sources are too old.

    Meant for an outside monitor: a timer that has stopped can't report itself.
    """
    found = service.catalogue(db)
    if found.status == "stale":
        response.status_code = 503
    return found
