"""Small streaming worker used to develop and exercise the InferScale gateway."""

import asyncio
import json
import random
from collections.abc import AsyncIterator
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, StreamingResponse
from pydantic import BaseModel

app = FastAPI(title="InferScale Mock Worker")
active_requests = 0
completed_requests = 0
fail_requests = False


class FailSwitch(BaseModel):
    enabled: bool = True


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/metrics", response_class=PlainTextResponse)
async def metrics() -> str:
    return (
        "# HELP mock_worker_active_requests Requests currently streaming.\n"
        "# TYPE mock_worker_active_requests gauge\n"
        f"mock_worker_active_requests {active_requests}\n"
        "# HELP mock_worker_completed_requests Completed streams.\n"
        "# TYPE mock_worker_completed_requests counter\n"
        f"mock_worker_completed_requests {completed_requests}\n"
    )


@app.post("/fail")
async def set_failure(switch: FailSwitch) -> dict[str, bool]:
    global fail_requests
    fail_requests = switch.enabled
    return {"failing": fail_requests}


@app.post("/v1/chat/completions")
async def chat(body: dict[str, Any]) -> StreamingResponse:
    global active_requests
    if fail_requests:
        raise HTTPException(status_code=503, detail="mock worker failure is enabled")

    active_requests += 1
    requested_tokens = body.get("max_tokens", 32)
    max_tokens = requested_tokens if isinstance(requested_tokens, int) else 32
    token_count = random.randint(8, max(8, min(max_tokens, 32)))
    delay = 0.02 * (1 + active_requests * 4)

    async def stream() -> AsyncIterator[str]:
        global active_requests, completed_requests
        try:
            for index in range(token_count):
                await asyncio.sleep(delay)
                chunk = {
                    "id": "mock-completion",
                    "object": "chat.completion.chunk",
                    "choices": [
                        {"index": 0, "delta": {"content": f"tok{index} "}, "finish_reason": None}
                    ],
                }
                yield f"data: {json.dumps(chunk)}\n\n"
            yield "data: [DONE]\n\n"
            completed_requests += 1
        finally:
            active_requests -= 1

    return StreamingResponse(stream(), media_type="text/event-stream")
