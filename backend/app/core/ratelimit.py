"""
In-process rate limiting (stdlib only).

Sliding window per visitor. The deploy target is one small process, so a shared
store (Redis) would be dead weight; with several workers each one counts for
itself, which still bounds abuse.
"""
import ipaddress
import math
import threading
import time
from collections import deque

from fastapi import Request, Response

from app.core.config import get_settings
from app.core.exceptions import TooManyRequestsError


def client_address(request: Request) -> str:
    header = get_settings().client_ip_header
    address = (header and request.headers.get(header)) or (request.client.host if request.client else "")
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 6:  # one connection gets a whole /64, so count that as one visitor
        return str(ipaddress.ip_network((ip, 64), strict=False))
    return address


class RateLimiter:
    """``Depends(RateLimiter(10))`` allows 10 calls a minute per visitor."""

    def __init__(self, limit: int, window_s: float = 60.0):
        self.limit = limit
        self.window_s = window_s
        self._hits: dict[str, deque[float]] = {}
        self._next_cleanup = 0.0
        self._lock = threading.Lock()

    def __call__(self, request: Request, response: Response) -> None:
        left = self.hit(client_address(request))
        response.headers["X-RateLimit-Limit"] = str(self.limit)
        response.headers["X-RateLimit-Remaining"] = str(left)

    def hit(self, key: str) -> int:
        """Count one call for ``key`` and return how many are left."""
        return self._use(key, count=True)

    def check(self, key: str) -> None:
        """Refuse ``key`` if its calls are used up, without counting this one."""
        self._use(key, count=False)

    def _use(self, key: str, count: bool) -> int:
        if not get_settings().RATE_LIMIT_ENABLED:
            return self.limit
        now = time.monotonic()
        with self._lock:
            self._clean_up(now)
            calls = self._hits.get(key, deque())
            while calls and now - calls[0] >= self.window_s:
                calls.popleft()
            if len(calls) >= self.limit:
                raise TooManyRequestsError(math.ceil(self.window_s - (now - calls[0])))
            if count:
                calls.append(now)
                self._hits[key] = calls
            return self.limit - len(calls)

    def _clean_up(self, now: float) -> None:
        """Forget visitors whose calls have all expired, once per window."""
        if now < self._next_cleanup:
            return
        self._next_cleanup = now + self.window_s
        self._hits = {
            key: calls for key, calls in self._hits.items() if calls and now - calls[-1] < self.window_s
        }


# State lives in the instance, so routes must share these.
login_limiter = RateLimiter(10)
signup_limiter = RateLimiter(10)
guest_limiter = RateLimiter(20)
upload_limiter = RateLimiter(6)
status_limiter = RateLimiter(120)  # the site asks about once a second while a résumé is read
stream_limiter = RateLimiter(12)
match_limiter = RateLimiter(30)    # scores many jobs per call
alert_limiter = RateLimiter(30)
browse_limiter = RateLimiter(120)

# Wrong passwords per email, whichever address they come from.
failed_logins = RateLimiter(10, 15 * 60)
# Links sent to one address, so nobody can flood a stranger's inbox.
mails_per_address = RateLimiter(5, 60 * 60)
