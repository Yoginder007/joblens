import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.domains.jobs.filters import JobFilters


class SubscriptionCreate(BaseModel):
    resume_id: uuid.UUID
    filters: JobFilters = Field(default_factory=JobFilters)
    min_score: float = Field(default=0.0, ge=0, le=100)
    frequency: Literal["daily", "weekly"] = "daily"
    channel: Literal["email", "webhook"] = "email"
    destination: str | None = Field(None, max_length=512)

    @model_validator(mode="after")
    def _destination_is_for_webhooks(self) -> "SubscriptionCreate":
        if self.channel == "webhook" and not self.destination:
            raise ValueError("a webhook needs its address in 'destination'")
        if self.channel == "email" and self.destination:
            raise ValueError("emails always go to your own address, so leave 'destination' out")
        return self


class SubscriptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    resume_id: uuid.UUID
    filters: JobFilters
    min_score: float
    frequency: str
    channel: str
    destination: str | None = None
    # False for emails until the person has clicked the link we sent to that address.
    confirmed: bool
    last_run_at: datetime | None = None
    created_at: datetime
    # Only running alerts are listed; the previous website still looks at this.
    is_active: bool = True


class SubscriptionCreated(SubscriptionResponse):
    # Only for webhooks, and shown only now: the key to check our signature with.
    signing_secret: str | None = None
