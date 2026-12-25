import uuid

from fastapi import APIRouter, Depends, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.ratelimit import alert_limiter
from app.domains.candidates.dependencies import CurrentCandidate
from app.domains.subscriptions.schemas import SubscriptionCreate, SubscriptionCreated, SubscriptionResponse
from app.domains.subscriptions.service import SubscriptionService

router = APIRouter(
    prefix="/api/subscriptions", tags=["Alerts"], dependencies=[Depends(alert_limiter)]
)


@router.post("", response_model=SubscriptionCreated, status_code=status.HTTP_201_CREATED)
def create_subscription(
    candidate: CurrentCandidate, payload: SubscriptionCreate, db: Session = Depends(get_db)
):
    """Send new jobs that fit a résumé and these filters, daily or weekly.

    Emails go to the person's own address, after they have clicked the link that
    this call sends there. Webhook calls are signed (standardwebhooks.com).
    """
    return SubscriptionService(db).create(candidate, payload)


@router.get("", response_model=list[SubscriptionResponse])
def list_subscriptions(candidate: CurrentCandidate, db: Session = Depends(get_db)):
    return SubscriptionService(db).list(candidate)


@router.delete("/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
def stop_subscription(candidate: CurrentCandidate, subscription_id: uuid.UUID, db: Session = Depends(get_db)):
    SubscriptionService(db).stop(candidate, subscription_id)


@router.post("/stop", status_code=status.HTTP_204_NO_CONTENT)
def stop_from_email(token: str, db: Session = Depends(get_db)):
    """Stop an alert with the token from its emails. Mail programs call this too."""
    SubscriptionService(db).stop_by_secret(token)


@router.get("/stop", include_in_schema=False)
def stop_page(token: str):
    # Opening a link must not change anything: mail scanners open every one.
    return RedirectResponse(f"{get_settings().site_url}/email#stop={token}", status.HTTP_303_SEE_OTHER)
