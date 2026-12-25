"""Configured workers, in-flight counts, and periodic health polling."""

import asyncio
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx
import yaml


@dataclass
class Worker:
    name: str
    url: str
    healthy: bool = False
    failed_checks: int = 0
    inflight: int = 0
    metrics_text: str = ""


@dataclass
class WorkerPool:
    workers: list[Worker]
    _client: httpx.AsyncClient = field(default_factory=lambda: httpx.AsyncClient(timeout=2.0))

    @classmethod
    def from_yaml(cls, path: str | Path) -> "WorkerPool":
        with Path(path).open(encoding="utf-8") as stream:
            configuration: dict[str, Any] = yaml.safe_load(stream) or {}
        workers = [Worker(name=item["name"], url=item["url"].rstrip("/")) for item in configuration["workers"]]
        if not workers:
            raise ValueError("At least one worker must be configured")
        return cls(workers=workers)

    async def check_worker(self, worker: Worker) -> None:
        try:
            response = await self._client.get(f"{worker.url}/health")
            response.raise_for_status()
        except httpx.HTTPError:
            worker.failed_checks += 1
            if worker.failed_checks >= 3:
                worker.healthy = False
            return

        worker.failed_checks = 0
        worker.healthy = True
        try:
            metrics = await self._client.get(f"{worker.url}/metrics")
            metrics.raise_for_status()
            worker.metrics_text = metrics.text
        except httpx.HTTPError:
            worker.metrics_text = ""

    async def check_all(self) -> None:
        await asyncio.gather(*(self.check_worker(worker) for worker in self.workers))

    async def health_loop(self) -> None:
        while True:
            await asyncio.sleep(2)
            await self.check_all()

    def healthy_workers(self) -> list[Worker]:
        return [worker for worker in self.workers if worker.healthy]

    @staticmethod
    def reserve(worker: Worker) -> None:
        worker.inflight += 1

    @staticmethod
    def release(worker: Worker) -> None:
        worker.inflight = max(0, worker.inflight - 1)

    async def close(self) -> None:
        await self._client.aclose()
