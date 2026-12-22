import ipaddress

from fastapi import FastAPI
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from starlette.requests import Request

from app.schemas.errors import rate_limit_handler

# one IPv6 connection usually controls a whole /64, so it counts as one client
IPV6_CLIENT_PREFIX = 64


def get_client_ip(request: Request) -> str:
    """
    Identify the client for rate limiting (see ADR 15).

    Render serves the backend through Cloudflare, which sets CF-Connecting-IP to
    the connecting client and rejects requests that send their own. The
    client-supplied start of X-Forwarded-For is never trusted. Without a valid
    CF-Connecting-IP (local runs, Docker Compose), fall back to the connecting
    address, which behind a proxy groups clients together instead of separating
    them.
    """
    header = request.headers.get("CF-Connecting-IP", "").strip()

    try:
        address = ipaddress.ip_address(header)
    except ValueError:
        return request.client.host

    if address.version == 6:
        if address.ipv4_mapped:
            return str(address.ipv4_mapped)

        network = ipaddress.ip_network(f"{address}/{IPV6_CLIENT_PREFIX}", strict=False)
        return str(network)

    return str(address)


limiter = Limiter(
    # rate limit based on the client address
    key_func=get_client_ip,
    default_limits=["100/minute"],
)


def enforce_route_limit(request: Request) -> None:
    """
    Apply the matched route's @limiter.limit before other dependencies run.

    slowapi checks a decorated route inside the endpoint wrapper, after FastAPI
    has resolved dependencies, so a request rejected by a dependency (such as a
    wrong admin token) would never count towards the limit. Use this as the first
    dependency of such routes. It marks the check as done, so the decorator does
    not count the request a second time.
    """
    endpoint = request.scope.get("endpoint")
    limiter._check_request_limit(request, endpoint, in_middleware=False)
    request.state._rate_limiting_complete = True


def setup_rate_limiting(app: FastAPI) -> None:
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_handler)
    app.add_middleware(SlowAPIMiddleware)
