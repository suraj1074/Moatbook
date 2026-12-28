from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Chip(BaseModel):
    """A passage the user selected in the viewer and attached to a message."""

    file: str = Field(max_length=500)
    text: str = Field(max_length=20_000)
    start_line: int | None = None
    end_line: int | None = None
    page: int | None = None
    end_page: int | None = None
    question: str | None = Field(default=None, max_length=4_000)


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=200_000)
    chips: list[Chip] = Field(default_factory=list, max_length=20)


class ChatContext(BaseModel):
    stock: str | None = None
    open_file: str | None = None


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1, max_length=200)
    context: ChatContext = Field(default_factory=ChatContext)
    model: str | None = None


class NewChat(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    messages: list[dict] = Field(default_factory=list)


class ChatUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    messages: list[dict] | None = None


class CreateStock(BaseModel):
    symbol: str = Field(max_length=60)
    name: str | None = Field(default=None, max_length=120)
