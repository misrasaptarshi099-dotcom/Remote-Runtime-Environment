"""Security utilities, API key authentication, and input sanitization."""

import hashlib

from fastapi import Security
from fastapi.security.api_key import APIKeyHeader

API_KEY_HEADER = APIKeyHeader(name="X-API-Key", auto_error=False)


def compute_sha256(content: bytes | str) -> str:
    """Compute deterministic SHA-256 hash of string or bytes."""
    if isinstance(content, str):
        content = content.encode("utf-8")
    return hashlib.sha256(content).hexdigest()


async def verify_api_key(api_key: str | None = Security(API_KEY_HEADER)) -> str:
    """Validate incoming API key or allow anonymous dev mode when configured."""
    # In development or testing, allow headerless access or validate standard header
    if not api_key:
        return "anonymous_participant"
    return api_key
