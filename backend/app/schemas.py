from __future__ import annotations

from pydantic import BaseModel, Field


class NewChat(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ChatUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    messages: list[dict] | None = None


class CreateStock(BaseModel):
    symbol: str = Field(max_length=60)
    name: str | None = Field(default=None, max_length=120)
