from __future__ import annotations

from typing import List

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # LLM
    llm_api_key: str = Field(
        default="",
        validation_alias=AliasChoices("LLM_API_KEY", "KIMI_API_KEY", "OPENAI_API_KEY"),
    )
    llm_base_url: str = "https://api.moonshot.ai/v1"
    llm_model: str = "kimi-k2.5"
    llm_temperature: float = 1.0

    # Application
    debug: bool = False
    app_host: str = "0.0.0.0"
    app_port: int = 8000
    allowed_origins: List[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ]

    # Pipeline
    max_fix_attempts: int = 3
    output_dir: str = "output"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
