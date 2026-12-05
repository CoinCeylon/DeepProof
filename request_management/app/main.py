"""DeepProof - Local FastAPI Application.

Owner: Person 2

Independent preparation application for request
management and receipt verification.
"""

from copy import deepcopy
from request_management.app.routers.corroborations import router as corroborations_router

from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

from request_management.app.routers.receipt_verification import (
    router as receipt_verification_router,
    RECEIPT_VERIFICATION_RESPONSES,
)

from request_management.app.routers.requests import (
    router as requests_router,
)

from request_management.app.routers.challenges import (
    router as challenges_router,
)


# --------------------------------------------------
# 1. FastAPI application
# --------------------------------------------------

app = FastAPI(
    title="DeepProof - Receipt Verification",
    description=(
        "Local development API for independent "
        "receipt verification."
    ),
    version="0.1.0",
)


# --------------------------------------------------
# 2. Register Person 2 routers
# --------------------------------------------------

app.include_router(
    receipt_verification_router
)

app.include_router(
    requests_router
)

app.include_router(
    challenges_router
)

app.include_router(corroborations_router)


# --------------------------------------------------
# 3. Health check endpoint
# --------------------------------------------------

@app.get(
    "/health",
    tags=["Health"],
)
async def health_check():

    return {
        "status": "ok",
        "service": "deepProof-receipt-verification",
    }


# --------------------------------------------------
# 4. Custom OpenAPI documentation
# --------------------------------------------------

def custom_openapi():

    if app.openapi_schema is not None:

        return app.openapi_schema

    openapi_schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    verification_operation = openapi_schema[
        "paths"
    ]["/api/receipts/verify"]["post"]

    response_examples = RECEIPT_VERIFICATION_RESPONSES[
        200
    ]["content"]["application/json"]["examples"]

    verification_operation[
        "responses"
    ]["200"]["content"]["application/json"]["examples"] = (
        deepcopy(response_examples)
    )

    app.openapi_schema = openapi_schema

    return app.openapi_schema


app.openapi = custom_openapi
