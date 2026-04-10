from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class DesignRequest(BaseModel):
    user_input: str = Field(
        ...,
        min_length=10,
        max_length=50000,
        description="Natural language description of the website to build or change to apply.",
    )
    existing_design: Optional[dict] = Field(
        default=None,
        description="Previously generated design output for incremental updates.",
    )
