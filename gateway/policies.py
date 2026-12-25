"""Pure worker-selection policies with no network or application state."""

import random
from dataclasses import dataclass
from typing import Sequence

from gateway.pool import Worker


@dataclass
class PolicyState:
    round_robin_index: int = 0


def _healthy(workers: Sequence[Worker]) -> list[Worker]:
    available = [worker for worker in workers if worker.healthy]
    if not available:
        raise ValueError("No healthy workers are available")
    return available


def round_robin(workers: Sequence[Worker], state: PolicyState) -> Worker:
    available = _healthy(workers)
    selected = available[state.round_robin_index % len(available)]
    state.round_robin_index += 1
    return selected


def least_connections(workers: Sequence[Worker], state: PolicyState | None = None) -> Worker:
    del state  # This policy has no mutable state.
    available = _healthy(workers)
    fewest = min(worker.inflight for worker in available)
    tied = [worker for worker in available if worker.inflight == fewest]
    return random.choice(tied)
