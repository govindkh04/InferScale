"""Configuration read from the process environment."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_key: str
    worker_url: str


def get_settings() -> Settings:
    return Settings(
        api_key=os.environ.get("API_KEY", ""),
        worker_url=os.environ.get("WORKER_URL", "http://127.0.0.1:8001").rstrip("/"),
    )
