"""Standalone account-mode application for local integration."""

import os

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import database, clock

from app.account_api import create_account_router
from app.device_api import create_device_router
from app.circle_api import create_circle_router


def create_account_app(*, hooks=None):
    """Create the isolated account onboarding application."""

    @asynccontextmanager
    async def lifespan(application):
        if os.environ.get("DEEPPROOF_DEMO_AUTH") == "1":
            raise RuntimeError(
                "Account application cannot run in demo mode."
            )

        from app import account_service as accounts

        accounts._require_account_mode()

        database.initialize_database()

        yield

    application = FastAPI(
        title="DeepProof Account Foundation",
        version="0.1.0",
        lifespan=lifespan,
    )

    application.include_router(
        create_account_router()
    )

    application.include_router(
        create_device_router()
    )

    application.include_router(
        create_circle_router(hooks=hooks)
    )

    @application.get("/api/health")
    def health():
        return {
            "status": "ok",
            "mode": "account",
            "scope": "account-foundation",
        }

    return application


app = create_account_app()
