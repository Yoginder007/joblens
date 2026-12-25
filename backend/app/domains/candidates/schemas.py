import uuid
from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints

# One spelling per address, so "Ravi@…" and "ravi@…" are the same person.
Email = Annotated[EmailStr, Field(max_length=255), AfterValidator(str.lower)]
# Postgres can't store a zero character.
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=255, pattern=r"^[^\x00]+$")]


Password = Annotated[str, Field(min_length=8, max_length=128)]


class CandidateCreate(BaseModel):
    email: Email
    full_name: Name


class SignupRequest(CandidateCreate):
    password: Password


class LoginRequest(BaseModel):
    email: Email
    password: str = Field(..., min_length=1, max_length=128)


class ForgottenPassword(BaseModel):
    email: Email


class LinkToken(BaseModel):
    """The token of a link that we sent by email."""

    token: str = Field(..., max_length=200)


class NewPassword(LinkToken):
    password: Password


class CandidateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    full_name: str
    created_at: datetime


class LoginResponse(CandidateResponse):
    """The only time a login's token is shown."""

    access_token: str
