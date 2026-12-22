import time
import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.config import settings

logger = structlog.get_logger()


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        # skip logging for health endpoint
        if request.url.path in ("/api/v1/health", "/api/v1/health/"):
            return await call_next(request)

        request_id = str(uuid.uuid4())
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)

        # TEMPORARY (#186): record the proxy headers Render passes on, to choose a
        # trusted client IP source for rate limiting. Never logged in production.
        # Remove once the staging investigation is recorded.
        proxy_details = {}
        if settings.ENVIRONMENT != "production":
            proxy_details = {
                "client_host": request.client.host if request.client else None,
                "x_forwarded_for": request.headers.get("X-Forwarded-For"),
                "cf_connecting_ip": request.headers.get("CF-Connecting-IP"),
                "true_client_ip": request.headers.get("True-Client-IP"),
                "x_real_ip": request.headers.get("X-Real-IP"),
                "forwarded": request.headers.get("Forwarded"),
            }

        logger.info(
            "request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            request_id=request_id,
            **proxy_details,
        )

        response.headers["X-Request-ID"] = request_id
        return response
