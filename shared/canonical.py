import hashlib
from typing import Any

import rfc8785


def canonical_serialize(data: dict[str, Any]) -> bytes:
    """Serialize JSON data using RFC 8785 (JCS)."""
    return rfc8785.dumps(data)


def sha256_hash(data: dict[str, Any]) -> str:
    """Return the SHA-256 hash as lowercase hexadecimal."""
    canonical_bytes = canonical_serialize(data)
    return hashlib.sha256(canonical_bytes).hexdigest()
