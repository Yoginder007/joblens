from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import AuthError
from app.core.security import extract_bearer_token
from app.domains.candidates.models import Candidate
from app.domains.candidates.repository import CandidateRepository


def get_token(authorization: Annotated[str | None, Header()] = None) -> str:
    return extract_bearer_token(authorization)


def get_current_candidate(
    token: Annotated[str, Depends(get_token)], db: Session = Depends(get_db)
) -> Candidate:
    """The person behind an ``Authorization: Bearer <token>`` header."""
    candidate = CandidateRepository(db).get_by_token(token)
    if candidate is None:
        raise AuthError("Your login has expired. Please log in again.")
    return candidate


def get_optional_candidate(
    authorization: Annotated[str | None, Header()] = None, db: Session = Depends(get_db)
) -> Candidate | None:
    """The same, for endpoints that also work without a login."""
    if not authorization:
        return None
    return CandidateRepository(db).get_by_token(extract_bearer_token(authorization))


LoginToken = Annotated[str, Depends(get_token)]
CurrentCandidate = Annotated[Candidate, Depends(get_current_candidate)]
OptionalCandidate = Annotated[Candidate | None, Depends(get_optional_candidate)]
