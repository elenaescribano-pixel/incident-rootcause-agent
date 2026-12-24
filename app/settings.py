"""Application settings. Every value can be overridden with an RCA_* environment variable."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RCA_", env_file=".env", extra="ignore")

    app_name: str = "Incident Root-Cause Agent"
    # SQLite by default; e.g. postgresql+psycopg://rca:rca@db:5432/rca for PostgreSQL.
    database_url: str = f"sqlite:///{ROOT / 'data' / 'app.db'}"
    # replay: serve committed traces only. live: also allow new runs with the LLM policy.
    mode: Literal["replay", "live"] = "replay"
    traces_path: Path = ROOT / "data" / "eval_traces.json"
    cors_origins: list[str] = ["http://localhost:8000", "http://127.0.0.1:8000"]
    reseed_on_start: bool = True


@lru_cache
def get_settings() -> Settings:
    return Settings()
