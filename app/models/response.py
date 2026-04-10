from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, Field


class DesignResponse(BaseModel):
    success: bool
    design: Optional[dict] = None
    error: Optional[str] = None
