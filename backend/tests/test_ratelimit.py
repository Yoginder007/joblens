"""RateLimiter unit tests."""
from types import SimpleNamespace

import pytest
from starlette.requests import Request
from starlette.responses import Response

import app.core.ratelimit as rl
from app.core.config import get_settings
from app.core.exceptions import TooManyRequestsError

pytestmark = pytest.mark.usefixtures("limits_on")


@pytest.fixture
def clock(monkeypatch):
    now = SimpleNamespace(time=1000.0)
    monkeypatch.setattr(rl.time, "monotonic", lambda: now.time)
    return now


def _request(ip: str = "203.0.113.7", **headers) -> Request:
    raw = [(name.replace("_", "-").lower().encode(), value.encode()) for name, value in headers.items()]
    return Request({"type": "http", "client": (ip, 1234), "headers": raw})


def test_limit_counts_each_visitor():
    limiter, reply = rl.RateLimiter(3), Response()
    for left in ("2", "1", "0"):
        limiter(_request(), reply)
        assert reply.headers["X-RateLimit-Remaining"] == left
    with pytest.raises(TooManyRequestsError) as refused:
        limiter(_request(), reply)
    assert refused.value.status_code == 429
    assert 1 <= int(refused.value.headers["Retry-After"]) <= 60
    limiter(_request("198.51.100.1"), reply)


def test_calls_are_forgotten_after_the_window(clock):
    limiter = rl.RateLimiter(2, 10.0)
    limiter.hit("a")
    clock.time += 6
    limiter.hit("a")
    with pytest.raises(TooManyRequestsError):
        limiter.hit("a")
    clock.time += 5  # the first call is 11 s old now, the second 5 s
    assert limiter.hit("a") == 0


def test_visitors_are_forgotten_after_the_window(clock):
    limiter = rl.RateLimiter(2, 10.0)
    limiter.hit("a")
    clock.time += 11
    limiter.check("a")  # empties the visitor's list without adding a call
    clock.time += 11
    limiter.hit("b")
    assert set(limiter._hits) == {"b"}


def test_check_does_not_count():
    limiter = rl.RateLimiter(1)
    for _ in range(5):
        limiter.check("a")
    limiter.hit("a")
    with pytest.raises(TooManyRequestsError):
        limiter.check("a")


def test_address_comes_from_the_proxy_only_on_render(monkeypatch):
    request = _request("10.0.0.1", CF_Connecting_IP="203.0.113.9", X_Forwarded_For="1.2.3.4")
    assert rl.client_address(request) == "10.0.0.1"
    monkeypatch.setattr(get_settings(), "RENDER", True)
    assert rl.client_address(request) == "203.0.113.9"
    assert rl.client_address(_request("10.0.0.1")) == "10.0.0.1"


def test_one_ipv6_connection_is_one_visitor():
    a, b, c = (rl.client_address(_request(ip)) for ip in ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", "2001:db8:1:3::1"))
    assert a == b != c


def test_switched_off_never_refuses(monkeypatch):
    monkeypatch.setattr(get_settings(), "RATE_LIMIT_ENABLED", False)
    limiter = rl.RateLimiter(1)
    for _ in range(5):
        limiter.hit("a")
