from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.config import Settings


class Chip(BaseModel):
    """A passage the user selected in the viewer and attached to a message."""

    file: str
    text: str
    start_line: int | None = None
    end_line: int | None = None
    page: int | None = None
    end_page: int | None = None
    question: str | None = None


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    text: str
    chips: list[Chip] = Field(default_factory=list)


class ChatContext(BaseModel):
    stock: str | None = None
    open_file: str | None = None


class ChatRequest(BaseModel):
    messages: list[ChatMessage] = Field(min_length=1)
    context: ChatContext = Field(default_factory=ChatContext)
    model: str | None = None


def check_chat_request(req: ChatRequest, settings: Settings) -> None:
    """Refuse a request over the limits in Settings (they stop a runaway client). Raises ValueError with the reason."""
    if len(req.messages) > settings.chat_max_messages:
        raise ValueError(f"A chat request may carry at most {settings.chat_max_messages} messages.")
    for m in req.messages:
        if len(m.text) > settings.chat_max_message_chars:
            raise ValueError(f"A message may be at most {settings.chat_max_message_chars} characters.")
        if len(m.chips) > settings.chat_max_chips:
            raise ValueError(f"A message may quote at most {settings.chat_max_chips} passages.")
        for c in m.chips:
            if len(c.text) > settings.chat_max_chip_chars:
                raise ValueError(f"A quoted passage may be at most {settings.chat_max_chip_chars} characters.")
            if c.question and len(c.question) > settings.chat_max_question_chars:
                raise ValueError(f"A question on a quoted passage may be at most {settings.chat_max_question_chars} characters.")


class NewChat(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ChatUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    messages: list[dict] | None = None


class CreateStock(BaseModel):
    symbol: str = Field(max_length=60)
    name: str | None = Field(default=None, max_length=120)
