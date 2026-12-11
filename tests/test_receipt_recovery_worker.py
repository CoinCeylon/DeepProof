"""Recovery lifecycle tests with no live database or Cardano calls."""

import asyncio
import threading
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import Mock

from fastapi import FastAPI

from decisions import receipt_recovery_worker as worker
from decisions.durable_receipt_recovery import DurableReceiptTrigger


def test_recovery_runs_repeatedly(monkeypatch):
    async def scenario():
        stop = asyncio.Event()
        calls = []
        loop = asyncio.get_running_loop()

        def recover(**kwargs):
            calls.append(kwargs)
            if len(calls) == 3:
                loop.call_soon_threadsafe(stop.set)
            return []

        monkeypatch.setattr(worker, "recover_pending_receipts", recover)

        service = object()
        source = object()

        await asyncio.wait_for(
            worker.run_receipt_recovery(
                stop=stop,
                receipt_service=service,
                recovery_source=source,
                interval=0.01,
            ),
            timeout=3,
        )

        assert len(calls) == 3
        assert all(
            call["receipt_service"] is service
            and call["recovery_source"] is source
            for call in calls
        )

    asyncio.run(scenario())


def test_recovery_survives_pass_failure(monkeypatch):
    async def scenario():
        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        calls = []

        def recover(**kwargs):
            calls.append(1)
            if len(calls) == 1:
                raise RuntimeError("Private diagnostic")
            loop.call_soon_threadsafe(stop.set)
            return []

        monkeypatch.setattr(worker, "recover_pending_receipts", recover)

        await asyncio.wait_for(
            worker.run_receipt_recovery(
                stop=stop,
                receipt_service=object(),
                recovery_source=object(),
                interval=0.01,
            ),
            timeout=3,
        )

        assert len(calls) == 2

    asyncio.run(scenario())


def test_stopped_worker_does_not_attempt_recovery(monkeypatch):
    async def scenario():
        stop = asyncio.Event()
        stop.set()

        recover = Mock()
        monkeypatch.setattr(worker, "recover_pending_receipts", recover)

        await worker.run_receipt_recovery(
            stop=stop,
            receipt_service=object(),
            recovery_source=object(),
        )

        recover.assert_not_called()

    asyncio.run(scenario())


def test_shutdown_waits_for_active_attempt(monkeypatch):
    async def scenario():
        stop = asyncio.Event()
        started = asyncio.Event()
        release = threading.Event()
        loop = asyncio.get_running_loop()
        calls = []

        def recover(**kwargs):
            calls.append(1)
            loop.call_soon_threadsafe(started.set)
            if not release.wait(timeout=3):
                raise RuntimeError("Test release timeout")
            return []

        monkeypatch.setattr(worker, "recover_pending_receipts", recover)

        task = asyncio.create_task(
            worker.run_receipt_recovery(
                stop=stop,
                receipt_service=object(),
                recovery_source=object(),
                interval=0.01,
            )
        )

        try:
            await asyncio.wait_for(started.wait(), timeout=2)
            stop.set()
            await asyncio.sleep(0.03)

            assert not task.done()
            assert len(calls) == 1
        finally:
            release.set()
            await asyncio.wait_for(task, timeout=3)

        assert len(calls) == 1

    asyncio.run(scenario())


def test_non_durable_service_is_not_scheduled():
    app = FastAPI()
    app.state.services = SimpleNamespace(receipt_service=object())

    original = app.router.lifespan_context

    assert worker.install_receipt_recovery_worker(app) is False
    assert app.router.lifespan_context is original


def test_lifecycle_preserved_and_installation_idempotent(monkeypatch):
    async def scenario():
        events = []
        started = asyncio.Event()

        @asynccontextmanager
        async def original(app):
            events.append("startup")
            yield {"original": True}
            events.append("shutdown")

        async def fake_worker(**kwargs):
            events.append("worker_started")
            started.set()
            await kwargs["stop"].wait()
            events.append("worker_stopped")

        monkeypatch.setattr(worker, "run_receipt_recovery", fake_worker)

        app = FastAPI(lifespan=original)
        app.state.services = SimpleNamespace(
            receipt_service=Mock(spec=DurableReceiptTrigger)
        )

        assert worker.install_receipt_recovery_worker(app) is True
        installed = app.router.lifespan_context

        assert worker.install_receipt_recovery_worker(app) is False
        assert app.router.lifespan_context is installed

        async with installed(app) as state:
            assert state == {"original": True}
            await asyncio.wait_for(started.wait(), timeout=2)

        assert events == [
            "startup",
            "worker_started",
            "worker_stopped",
            "shutdown",
        ]

    asyncio.run(scenario())
