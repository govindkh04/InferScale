"""HTTP endpoints and API-key authentication for the gateway."""

import secrets
import time
from typing import Any

import httpx
from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import StreamingResponse

from gateway.config import get_settings
from gateway.policies import least_connections, round_robin
from gateway.proxy import open_worker_stream, read_completion, relay_sse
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


@router.post("/v1/chat/completions", response_model=None)
async def create_chat_completion(
    request: Request,
    body: ChatCompletionRequest,
    authorization: str | None = Header(default=None, alias="Authorization"),
) -> dict[str, Any] | StreamingResponse:
    require_api_key(authorization)
    payload = body.model_dump(exclude_none=True)
    pool = request.app.state.worker_pool
    workers = pool.healthy_workers()
    if not workers:
        raise HTTPException(status_code=503, detail="No healthy workers are available")
    state = request.app.state.policy_state
    if request.app.state.policy == "round_robin":
        worker = round_robin(workers, state)
    else:
        worker = least_connections(workers, state)
    pool.reserve(worker)
    try:
        client, response = await open_worker_stream(payload, worker.url)
    except httpx.HTTPError as exc:
        pool.release(worker)
        raise HTTPException(status_code=502, detail="Worker request failed") from exc

    if body.stream:
        async def stream():
            try:
                async for line in relay_sse(response):
                    yield line
            finally:
                await response.aclose()
                await client.aclose()
                pool.release(worker)

        return StreamingResponse(stream(), media_type="text/event-stream")

    try:
        completion_id, content = await read_completion(response)
        return {
            "id": completion_id,
            "object": "chat.completion",
            "created": int(time.time()),
            "model": body.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        }
    finally:
        await response.aclose()
        await client.aclose()
        pool.release(worker)


@router.get("/v1/models")
async def list_models() -> dict[str, object]:
    return {
        "object": "list",
        "data": [{"id": "inferscale-mock", "object": "model", "owned_by": "inferscale"}],
    }


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
