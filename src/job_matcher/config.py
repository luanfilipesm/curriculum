from __future__ import annotations

import os

from dotenv import load_dotenv
from pydantic import BaseModel, Field


load_dotenv()


class AppConfig(BaseModel):
    openai_api_key: str | None = Field(default_factory=lambda: os.getenv("OPENAI_API_KEY"))
    openai_model: str = Field(default_factory=lambda: os.getenv("OPENAI_MODEL", "gpt-4.1-mini"))
    max_jobs: int = Field(default_factory=lambda: int(os.getenv("MAX_JOBS", "30")))
    candidate_profile_path: str = Field(default_factory=lambda: os.getenv("CANDIDATE_PROFILE_PATH", "candidate_profile.json"))
    browser_headless: bool = Field(
        default_factory=lambda: os.getenv("BROWSER_HEADLESS", "false").strip().lower() in {"1", "true", "yes"}
    )
