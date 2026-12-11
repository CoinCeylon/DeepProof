"""Lifecycle-managed recovery using the existing durable receipt service."""

import asyncio
import logging
from contextlib import asynccontextmanager

from decisions.durable_receipt_recovery import (
    AuthoritativeReceiptRecoverySource,
    DurableReceiptTrigger,
)
from decisions.receipt_recovery import recover_pending_receipts

logger = logging.getLogger(__name__)

RECOVERY_INTERVAL_SECONDS = 30.0


async def run_receipt_recovery(
    *,
    stop,
    receipt_service,
    recovery_source,
    interval=RECOVERY_INTERVAL_SECONDS,
):
    if interval <= 0:
        raise ValueError("Recovery interval must be positive")

    while not stop.is_set():
        try:
            await asyncio.to_thread(
                recover_pending_receipts,
                recovery_source=recovery_source,
                receipt_service=receipt_service,
            )
        except Exception as error:
            # Do not expose receipt payloads, credentials or remote responses.
            logger.warning(
                "Receipt recovery pass failed: %s",
                type(error).__name__,
            )

        if stop.is_set():
            break

        try:
            await asyncio.wait_for(stop.wait(), timeout=interval)
        except asyncio.TimeoutError:
            pass


def install_receipt_recovery_worker(application):
    service = application.state.services.receipt_service

    # Never automatically execute injected or non-durable receipt services.
    if not isinstance(service, DurableReceiptTrigger):
        return False

    if getattr(application.state, "receipt_recovery_installed", False):
        return False

    original_lifespan = application.router.lifespan_context

    @asynccontextmanager
    async def lifespan(app):
        async with original_lifespan(app) as state:
            stop = asyncio.Event()

            task = asyncio.create_task(
                run_receipt_recovery(
                    stop=stop,
                    receipt_service=service,
                    recovery_source=AuthoritativeReceiptRecoverySource(),
                ),
                name="deepproof-receipt-recovery",
            )

            try:
                yield state
            finally:
                # Finish an active durable attempt rather than abandoning it.
                stop.set()
                await task

    application.router.lifespan_context = lifespan
    application.state.receipt_recovery_installed = True
    return True
