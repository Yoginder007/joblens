"""
Domain exceptions + the FastAPI handler.

Services raise these (transport-agnostic); the handler translates them to HTTP so
business logic never imports ``HTTPException``. Anything unexpected is answered
by ``core/middleware.py``.
"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class AppError(Exception):
    status_code = 500
    detail = "Internal server error"
    headers: dict[str, str] | None = None

    def __init__(self, detail: str | None = None):
        if detail is not None:
            self.detail = detail
        super().__init__(self.detail)


class NotFoundError(AppError):
    status_code = 404
    detail = "Resource not found"


class ConflictError(AppError):
    status_code = 409
    detail = "Resource conflict"


class ValidationError(AppError):
    status_code = 422
    detail = "Validation failed"


class AuthError(AppError):
    status_code = 401
    detail = "Unauthorized"


class ForbiddenError(AppError):
    status_code = 403
    detail = "Forbidden"


class UnavailableError(AppError):
    """Something outside JobLens that we need doesn't work right now."""

    status_code = 503


class TooManyRequestsError(AppError):
    status_code = 429

    def __init__(self, retry_after_s: int):
        wait = f"{retry_after_s} seconds" if retry_after_s < 120 else f"{round(retry_after_s / 60)} minutes"
        super().__init__(f"Too many requests. Please try again in {wait}.")
        self.headers = {"Retry-After": str(retry_after_s)}


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def _app_error_handler(request: Request, exc: AppError):
        return JSONResponse({"detail": exc.detail}, exc.status_code, exc.headers)
