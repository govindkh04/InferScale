"""Configuration read from the process environment."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_key: str
    workers_config: str
    policy: str


def get_settings() -> Settings:
    return Settings(
        api_key=os.environ.get("API_KEY", ""),
        workers_config=os.environ.get("WORKERS_CONFIG", "config/workers.yaml"),
        policy=os.environ.get("POLICY", "round_robin").lower(),
    )
