"""FastAPI application entry point for the InferScale gateway."""

import asyncio
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse

from gateway.api import router
from gateway.config import get_settings
from gateway.pool import WorkerPool
from gateway.policies import PolicyState


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.policy not in {"round_robin", "least_connections"}:
        raise ValueError("POLICY must be 'round_robin' or 'least_connections'")
    pool = WorkerPool.from_yaml(settings.workers_config)
    app.state.worker_pool = pool
    app.state.policy = settings.policy
    app.state.policy_state = PolicyState()
    await pool.check_all()
    health_task = asyncio.create_task(pool.health_loop())
    try:
        yield
    finally:
        health_task.cancel()
        try:
            await health_task
        except asyncio.CancelledError:
            pass
        await pool.close()


app = FastAPI(title="InferScale Gateway", lifespan=lifespan)
app.include_router(router)


@app.middleware("http")
async def add_request_id(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid4())
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


@app.exception_handler(RequestValidationError)
async def bad_request_body(_: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(status_code=400, content=jsonable_encoder({"detail": exc.errors()}))
