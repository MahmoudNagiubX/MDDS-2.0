from app import create_app
from app.core.rate_limit import SlidingWindowLimiter


def test_limiter_recovers_after_window():
    now = [0.0]
    limiter = SlidingWindowLimiter(max_attempts=2, window_seconds=60, clock=lambda: now[0])
    assert limiter.allow("a") and limiter.allow("a")
    assert not limiter.allow("a")
    assert limiter.allow("b")
    now[0] = 60.0
    assert limiter.allow("a")


def test_login_attempts_are_limited(tmp_path):
    app = create_app({
        "SECRET_KEY": "test",
        "DATABASE_PATH": tmp_path / "app.db",
        "INSTANCE_PATH": tmp_path / "instance",
        "TESTING": True,
        "WTF_CSRF_ENABLED": False,
        "AUTH_ATTEMPTS_PER_MINUTE": 3,
    })
    client = app.test_client()
    body = {"identifier": "nobody@example.test", "password": "wrong"}
    assert [client.post("/api/auth/login", json=body).status_code for _ in range(4)] == [401, 401, 401, 429]
    assert client.get("/api/health").status_code == 200
