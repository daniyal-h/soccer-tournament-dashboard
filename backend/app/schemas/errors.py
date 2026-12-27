from collections.abc import Mapping

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from slowapi.errors import RateLimitExceeded
from starlette.exceptions import HTTPException as StarletteHTTPException

# Base exception


class AppError(Exception):
    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


# Typed exceptions


class NotFoundError(AppError):
    status_code = 404
    code = "NOT_FOUND"


class UnauthorizedError(AppError):
    status_code = 403
    code = "UNAUTHORIZED"


class BadRequestError(AppError):
    status_code = 400
    code = "BAD_REQUEST"


class ConflictError(AppError):
    status_code = 409
    code = "CONFLICT"


class RateLimitedError(AppError):
    status_code = 429
    code = "RATE_LIMITED"


class ServiceUnavailableError(AppError):
    status_code = 503
    code = "SERVICE_UNAVAILABLE"


# Error envelope


def error_response(
    status_code: int,
    code: str,
    message: str,
    headers: Mapping[str, str] | None = None,
) -> JSONResponse:
    """Build the standard error body: {"error": {"status", "code", "message"}}."""
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "status": status_code,
                "code": code,
                "message": message,
            }
        },
        headers=dict(headers) if headers else None,
    )


# codes for errors raised by the framework rather than the application
HTTP_ERROR_CODES = {
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
}

HTTP_ERROR_MESSAGES = {
    404: "Not found",
    405: "Method not allowed",
}


# Exception handlers


def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.status_code, exc.code, exc.message)


def rate_limit_handler(_request: Request, exc: RateLimitExceeded) -> JSONResponse:
    return error_response(
        429,
        "RATE_LIMITED",
        "Rate limit exceeded. Please try again later.",
        headers=getattr(exc, "headers", None),
    )


def _error_location(error: Mapping) -> str:
    return ".".join(str(part) for part in error.get("loc", ()))


def validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # name only the invalid parameters: never echo the submitted values back
    locations = sorted({_error_location(error) for error in exc.errors()} - {""})
    message = "Invalid request"
    if locations:
        message = f"{message}: {', '.join(locations)}"

    return error_response(422, "VALIDATION_ERROR", message)


def http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    status_code = exc.status_code
    code = HTTP_ERROR_CODES.get(status_code, "HTTP_ERROR")
    message = HTTP_ERROR_MESSAGES.get(status_code, "Request failed")

    return error_response(status_code, code, message, headers=exc.headers)


def unhandled_error_handler(_request: Request, _exc: Exception) -> JSONResponse:
    # Starlette re-raises the exception after this response, so Sentry still reports it
    return error_response(500, "INTERNAL_ERROR", "Internal server error")
