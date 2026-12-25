import pytest

import gateway.policies as policies
from gateway.policies import PolicyState, least_connections, round_robin
from gateway.pool import Worker


def make_worker(name: str, *, inflight: int = 0, healthy: bool = True) -> Worker:
    return Worker(name=name, url=f"http://{name}:8001", inflight=inflight, healthy=healthy)


def test_round_robin_splits_300_requests_evenly() -> None:
    workers = [make_worker(f"worker-{index}") for index in range(3)]
    state = PolicyState()
    counts = {worker.name: 0 for worker in workers}

    for _ in range(300):
        counts[round_robin(workers, state).name] += 1

    assert counts == {"worker-0": 100, "worker-1": 100, "worker-2": 100}


def test_round_robin_skips_unhealthy_workers() -> None:
    workers = [make_worker("down", healthy=False), make_worker("up")]
    assert round_robin(workers, PolicyState()).name == "up"


def test_round_robin_raises_when_no_worker_is_healthy() -> None:
    with pytest.raises(ValueError, match="No healthy workers"):
        round_robin([make_worker("down", healthy=False)], PolicyState())


def test_least_connections_selects_worker_with_fewest_requests() -> None:
    workers = [make_worker("busy", inflight=4), make_worker("free", inflight=1)]
    assert least_connections(workers).name == "free"


def test_least_connections_randomly_breaks_ties(monkeypatch: pytest.MonkeyPatch) -> None:
    workers = [
        make_worker("busy", inflight=3),
        make_worker("tie-a", inflight=1),
        make_worker("tie-b", inflight=1),
    ]
    monkeypatch.setattr(policies.random, "choice", lambda candidates: candidates[-1])
    assert least_connections(workers).name == "tie-b"


def test_least_connections_skips_unhealthy_workers() -> None:
    workers = [make_worker("down", inflight=0, healthy=False), make_worker("up", inflight=2)]
    assert least_connections(workers).name == "up"


def test_least_connections_raises_when_no_worker_is_healthy() -> None:
    with pytest.raises(ValueError, match="No healthy workers"):
        least_connections([make_worker("down", healthy=False)])
