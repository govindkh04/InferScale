"""HTTP endpoints and API-key authentication for the gateway."""

import secrets

from fastapi import APIRouter, Header, HTTPException

from gateway.config import get_settings
from gateway.schemas import ChatCompletionRequest

router = APIRouter()


def require_api_key(authorization: str | None) -> None:
    expected = get_settings().api_key
    if not expected:
        raise HTTPException(status_code=503, detail="API_KEY is not configured")
    if authorization is None or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")
    supplied = authorization.removeprefix("Bearer ")
    if not secrets.compare_digest(supplied, expected):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")


@router.post("/v1/chat/completions")
async def create_chat_completion(
    body: ChatCompletionRequest,
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> None:
    require_api_key(authorization)
    raise HTTPException(
        status_code=501,
        detail="Worker routing and streaming proxy are the next implementation step",
    )


@router.get("/v1/models")
async def list_models() -> dict[str, object]:
    return {
        "object": "list",
        "data": [{"id": "inferscale-mock", "object": "model", "owned_by": "inferscale"}],
    }


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
