"""Turns the API key on a request into an owner_id.

Endpoints get the owner only through ChatOwnerId or OwnerId, never from a
request field.
"""

import uuid
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from fastapi.security import APIKeyHeader, APIKeyQuery

from app.keys import KeyKind, find_key

key_header = APIKeyHeader(name="X-API-Key", auto_error=False)
# The widget streams with EventSource, which can't send headers.
key_query = APIKeyQuery(name="api_key", auto_error=False)


async def _authenticate(request: Request, key: str | None, required: KeyKind) -> uuid.UUID:
    if not key:
        raise HTTPException(status_code=401, detail="Missing API key.")
    async with request.app.state.sessions() as session:
        match = await find_key(session, key)
    if match is None:
        raise HTTPException(status_code=401, detail="Invalid API key.")
    if match.kind != required:
        raise HTTPException(status_code=403, detail=f"This endpoint needs a {required} key.")
    return match.owner_id


async def require_chat_key(
    request: Request,
    header_key: Annotated[str | None, Depends(key_header)],
    query_key: Annotated[str | None, Depends(key_query)],
) -> uuid.UUID:
    return await _authenticate(request, header_key or query_key, "chat")


async def require_owner_key(
    request: Request,
    header_key: Annotated[str | None, Depends(key_header)],
) -> uuid.UUID:
    # Header only: a secret key in a URL would end up in access logs.
    return await _authenticate(request, header_key, "owner")


ChatOwnerId = Annotated[uuid.UUID, Depends(require_chat_key)]
OwnerId = Annotated[uuid.UUID, Depends(require_owner_key)]
