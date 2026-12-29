from __future__ import annotations

from pydantic import BaseModel, Field


class CreateStock(BaseModel):
    symbol: str = Field(max_length=60)
    name: str | None = Field(default=None, max_length=120)
