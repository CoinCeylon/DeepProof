"""Authenticated, read-only receipt history and retrieval."""

import re
import sqlite3
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from app.receipt_query_service import (
    ReceiptAccessError,
    ReceiptUnavailableError,
    list_owned_receipts,
    retrieve_owned_receipt,
)
from request_management.app.services.authentication_compatibility import (
    get_authoritative_identity,
)
from request_management.app.services.request_api_dependencies import (
    RequestStatusDependencies,
    get_request_status_dependencies,
)
from request_management.app.services.request_query_service import (
    QueryNotFoundError,
    QueryIntegrityError,
)


from fastapi.routing import APIRoute
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import (
    request_validation_exception_handler,
)
from starlette.exceptions import HTTPException as StarletteHTTPException


class ReceiptNoStoreRoute(APIRoute):
    """Prevent caching of receipt responses and route errors."""

    def get_route_handler(self):
        original = super().get_route_handler()

        async def handler(request):
            try:
                response = await original(request)

            except StarletteHTTPException as exc:
                headers = {
                    key: value
                    for key, value in (exc.headers or {}).items()
                    if key.lower() != "cache-control"
                }

                headers["Cache-Control"] = "no-store"

                raise StarletteHTTPException(
                    status_code=exc.status_code,
                    detail=exc.detail,
                    headers=headers,
                ) from None

            except RequestValidationError as exc:
                response = await request_validation_exception_handler(
                    request, exc
                )

            except Exception:
                response = JSONResponse(
                    status_code=503,
                    content={
                        "detail": {
                            "code": "RECEIPT_UNAVAILABLE",
                            "message": (
                                "Receipt information is "
                                "currently unavailable."
                            ),
                        }
                    },
                )

            response.headers["Cache-Control"] = "no-store"

            return response

        return handler


router = APIRouter(
    prefix="/api/receipts",
    tags=["Receipts"],
    route_class=ReceiptNoStoreRoute,
)

NO_STORE = {"Cache-Control": "no-store"}

REQUEST_ID_PATTERN = re.compile(
    r"req_[0-9a-f]{8}-[0-9a-f]{4}-"
    r"[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
)


def error_response(status, code, message):
    return JSONResponse(
        status_code=status,
        content={
            "detail": {
                "code": code,
                "message": message,
            }
        },
        headers=NO_STORE,
    )


def execute_query(operation):
    try:
        result = operation()

        return JSONResponse(
            content=result,
            headers=NO_STORE,
        )

    except ReceiptAccessError:
        return error_response(
            403,
            "ACCESS_DENIED",
            "Receipt access denied.",
        )

    except QueryNotFoundError:
        return error_response(
            404,
            "RECEIPT_NOT_FOUND",
            "Receipt not found.",
        )

    except (
        ReceiptUnavailableError,
        QueryIntegrityError,
        sqlite3.Error,
        RuntimeError,
        ValueError,
        TypeError,
        KeyError,
        OSError,
    ):
        return error_response(
            503,
            "RECEIPT_UNAVAILABLE",
            "Receipt information is currently unavailable.",
        )


@router.get("")
def receipt_history(
    identity: Annotated[
        object, Depends(get_authoritative_identity)
    ],
    dependencies: Annotated[
        RequestStatusDependencies,
        Depends(get_request_status_dependencies),
    ],
    limit: Annotated[int, Query(ge=1, le=20)] = 20,
    offset: Annotated[
        int, Query(ge=0, le=1000000)
    ] = 0,
):
    return execute_query(
        lambda: list_owned_receipts(
            identity=identity,
            dependencies=dependencies,
            limit=limit,
            offset=offset,
        )
    )


@router.get("/{request_id}")
def stored_receipt(
    request_id: str,
    identity: Annotated[
        object, Depends(get_authoritative_identity)
    ],
    dependencies: Annotated[
        RequestStatusDependencies,
        Depends(get_request_status_dependencies),
    ],
):
    if REQUEST_ID_PATTERN.fullmatch(request_id) is None:
        return error_response(
            422,
            "INVALID_REQUEST_ID",
            "Invalid request identifier.",
        )

    return execute_query(
        lambda: retrieve_owned_receipt(
            identity=identity,
            request_id=request_id,
            dependencies=dependencies,
        )
    )
