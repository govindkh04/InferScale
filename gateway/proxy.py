"""Open and relay responses from a configured worker."""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from gateway.config import get_settings


async def open_worker_stream(
    payload: dict[str, Any],
) -> tuple[httpx.AsyncClient, httpx.Response]:
    client = httpx.AsyncClient(timeout=None)
    request_payload = {**payload, "stream": True}
    request = client.build_request(
        "POST",
        f"{get_settings().worker_url}/v1/chat/completions",
        json=request_payload,
        headers={"Accept": "text/event-stream"},
    )
    try:
        response = await client.send(request, stream=True)
        if response.is_error:
            status = response.status_code
            await response.aclose()
            await client.aclose()
            raise httpx.HTTPStatusError(
                f"Worker returned HTTP {status}", request=request, response=response
            )
        return client, response
    except Exception:
        await client.aclose()
        raise


async def relay_sse(response: httpx.Response) -> AsyncIterator[str]:
    async for line in response.aiter_lines():
        yield f"{line}\n"


async def read_completion(response: httpx.Response) -> tuple[str, str]:
    content: list[str] = []
    completion_id = "mock-completion"
    async for line in response.aiter_lines():
        if not line.startswith("data: "):
            continue
        data = line[6:]
        if data == "[DONE]":
            break
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            continue
        completion_id = chunk.get("id", completion_id)
        choices = chunk.get("choices", [])
        if choices:
            content.append(choices[0].get("delta", {}).get("content", ""))
    return completion_id, "".join(content)
