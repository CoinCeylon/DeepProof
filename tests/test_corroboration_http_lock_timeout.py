import pytest

from app import corroboration_authoritative_http as http
from app import corroboration_service as service


class ControlledLock:
    def __init__(self, acquired):
        self.acquired = acquired
        self.acquire_calls = []
        self.release_calls = 0

    def acquire(self, *, timeout):
        self.acquire_calls.append(timeout)
        return self.acquired

    def release(self):
        self.release_calls += 1


def test_http_lock_timeout_raises_dependency_error(monkeypatch):
    lock = ControlledLock(False)

    monkeypatch.setattr(
        http, "_http_submission_locks", (lock,)
    )

    with pytest.raises(
        service.CorroborationDependencyError
    ):
        with http._http_submission_guard(
            "test-idempotency-key",
            ("user", "device", "request", "key"),
        ):
            pytest.fail("Timed-out lock entered")

    assert lock.acquire_calls == [10]
    assert lock.release_calls == 0


def test_http_lock_released_after_success(monkeypatch):
    lock = ControlledLock(True)

    monkeypatch.setattr(
        http, "_http_submission_locks", (lock,)
    )

    with http._http_submission_guard(
        "test-idempotency-key", ("scope",)
    ):
        assert lock.release_calls == 0

    assert lock.acquire_calls == [10]
    assert lock.release_calls == 1


def test_http_lock_released_after_exception(monkeypatch):
    lock = ControlledLock(True)

    monkeypatch.setattr(
        http, "_http_submission_locks", (lock,)
    )

    with pytest.raises(ValueError):
        with http._http_submission_guard(
            "test-idempotency-key", ("scope",)
        ):
            raise ValueError("Controlled failure")

    assert lock.release_calls == 1


def test_unkeyed_submission_does_not_acquire_lock(monkeypatch):
    lock = ControlledLock(False)

    monkeypatch.setattr(
        http, "_http_submission_locks", (lock,)
    )

    with http._http_submission_guard(None, ("scope",)):
        pass

    assert lock.acquire_calls == []
    assert lock.release_calls == 0


def test_http_dependency_refusal_contract():
    response = http.refusal("DEPENDENCY_UNAVAILABLE")

    assert response.status_code == 503
    assert response.headers["Cache-Control"] == "no-store"
