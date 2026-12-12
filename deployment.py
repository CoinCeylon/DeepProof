"""Explicit single-worker consolidated DeepProof deployment."""

import os
from pathlib import Path


def required_environment(name):
    value = os.environ.get(name)

    if not value or value != value.strip():
        raise RuntimeError(
            f"Missing or invalid deployment configuration: {name}"
        )

    return value


def configured_values(name, *, allow_empty=False):
    if allow_empty and name in os.environ:
        if os.environ[name] == "":
            return ()

    raw = required_environment(name)
    values = tuple(raw.split(","))

    if any(
        not value or value != value.strip()
        for value in values
    ):
        raise RuntimeError(
            f"Invalid deployment collection: {name}"
        )

    if len(set(values)) != len(values):
        raise RuntimeError(
            f"Duplicate deployment configuration: {name}"
        )

    return values


def create_deployment_app():
    if os.environ.get("DEEPPROOF_DEMO_AUTH") == "1":
        raise RuntimeError(
            "Demo authentication is forbidden in deployment"
        )

    database_path = Path(
        required_environment("DEEPPROOF_DB_PATH")
    )

    runtime_root = Path(
        required_environment("DEEPPROOF_MIDNIGHT_ROOT")
    )

    witness_key = Path(
        required_environment("DEEPPROOF_WITNESS_KEY_PATH")
    )

    for path in (database_path, runtime_root, witness_key):
        if not path.is_absolute():
            raise RuntimeError(
                "Deployment paths must be absolute"
            )

    if not database_path.parent.is_dir():
        raise RuntimeError(
            "Database parent directory must already exist"
        )

    if not runtime_root.is_dir():
        raise RuntimeError(
            "Midnight runtime directory unavailable"
        )

    if not witness_key.is_file() or witness_key.is_symlink():
        raise RuntimeError(
            "Existing protected witness key required"
        )

    required_environment(
        "DEEPPROOF_CARDANO_SERVICE_TOKEN"
    )

    request_types = configured_values(
        "DEEPPROOF_ALLOWED_REQUEST_TYPES"
    )

    currencies = configured_values(
        "DEEPPROOF_SUPPORTED_CURRENCIES",
        allow_empty=True
    )

    recipient_types = configured_values(
        "DEEPPROOF_RECIPIENT_REQUIRED_TYPES",
        allow_empty=True
    )

    from app import database

    if Path(database.DATABASE_PATH).resolve() != database_path.resolve():
        raise RuntimeError(
            "Configured database does not match active database"
        )

    from app.request_creation_integration import (
        build_request_creation_dependencies,
    )

    from main import create_consolidated_midnight_app

    dependencies = build_request_creation_dependencies(
        allowed_request_types=request_types,
        supported_currencies=currencies,
        recipient_required_types=recipient_types,
    )

    return create_consolidated_midnight_app(
        runtime_root=runtime_root,
        witness_key_path=witness_key,
        request_creation_dependencies=dependencies,
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        create_deployment_app(),
        host="127.0.0.1",
        port=8000,
        workers=1,
        access_log=False,
    )
