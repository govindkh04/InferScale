"""Configuration read from the process environment."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    api_key: str


def get_settings() -> Settings:
    return Settings(api_key=os.environ.get("API_KEY", ""))
