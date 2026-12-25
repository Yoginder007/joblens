from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.ratelimit import guest_limiter, login_limiter, signup_limiter, status_limiter
from app.domains.candidates.dependencies import CurrentCandidate, LoginToken, OptionalCandidate
from app.domains.candidates.models import Candidate
from app.domains.candidates.schemas import (
    CandidateCreate,
    CandidateResponse,
    LinkToken,
    LoginRequest,
    LoginResponse,
    SignupRequest,
)
from app.domains.candidates.service import CandidateService

router = APIRouter(prefix="/api/candidates", tags=["Candidates"])
auth_router = APIRouter(prefix="/api/auth", tags=["Auth"])


def _signed_in(result: tuple[Candidate, str]) -> LoginResponse:
    candidate, token = result
    return LoginResponse(**CandidateResponse.model_validate(candidate).model_dump(), access_token=token)


@router.post(
    "", response_model=LoginResponse, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(guest_limiter)],
)
def register_guest(payload: CandidateCreate, db: Session = Depends(get_db)):
    """Start a guest visit without a password. Each visit gets its own record."""
    return _signed_in(CandidateService(db).register_guest(payload))


@router.get("/me", response_model=CandidateResponse, dependencies=[Depends(status_limiter)])
def get_me(candidate: CurrentCandidate):
    """The signed-in person."""
    return candidate


@auth_router.post(
    "/signup", response_model=LoginResponse, status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(signup_limiter)],
)
def signup(payload: SignupRequest, visitor: OptionalCandidate, db: Session = Depends(get_db)):
    """Create an account. A guest who sends their own login keeps their résumé and alerts."""
    return _signed_in(CandidateService(db).signup(payload, visitor))


@auth_router.post("/login", response_model=LoginResponse, dependencies=[Depends(login_limiter)])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    """Log in with email and password. Other logins of the same person stay valid."""
    return _signed_in(CandidateService(db).login(payload))


@auth_router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(status_limiter)])
def logout(token: LoginToken, db: Session = Depends(get_db)):
    """End this login."""
    CandidateService(db).logout(token)


@auth_router.post("/confirm-email", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(login_limiter)])
def confirm_email(payload: LinkToken, db: Session = Depends(get_db)):
    """Confirm an address with the token from the link we sent there."""
    CandidateService(db).confirm_email(payload.token)


@auth_router.post(
    "/confirm-email/send", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(login_limiter)]
)
def send_confirmation(candidate: CurrentCandidate, db: Session = Depends(get_db)):
    """Send that link again."""
    CandidateService(db).send_confirmation(candidate)
