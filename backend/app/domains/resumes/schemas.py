import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.services.parsing import MAX_YEARS


class ResumeUploadResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    candidate_id: uuid.UUID
    file_name: str
    status: str
    created_at: datetime


class ResumeCorrection(BaseModel):
    # null: "I'd rather not say", then jobs aren't sorted out by experience
    total_years_experience: float | None = Field(ge=0, le=MAX_YEARS)


class ResumeDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    candidate_id: uuid.UUID
    file_name: str
    status: str
    parsed_data: dict[str, Any] | None = None
    error: str | None = None
    created_at: datetime
    updated_at: datetime
