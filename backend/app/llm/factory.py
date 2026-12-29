"""Chooses the provider for a model and builds its client.

A model in `Settings.models` names its provider (`provider="bedrock"`). Switching a model to another provider is
a settings change; adding a provider is one entry in `PROVIDERS`.
"""
from __future__ import annotations

from collections.abc import Callable

from app.config import Settings
from app.llm.base import LLM, LLMError
from app.llm.bedrock import BedrockLLM

# A builder reads what it needs from Settings, checks that credentials work, and returns a ready client.
# It raises LLMError (with a message the user can act on) when it cannot.
Builder = Callable[[Settings], LLM]


def _bedrock(settings: Settings) -> LLM:
    return BedrockLLM(settings.aws_region, settings.aws_profile, settings.show_thinking)


PROVIDERS: dict[str, Builder] = {
    "bedrock": _bedrock,
}


def make_llm(settings: Settings, model_key: str | None = None) -> LLM:
    key = model_key or settings.default_model
    spec = settings.models.get(key)
    if spec is None:
        raise LLMError(f"Unknown model '{key}'.")
    builder = PROVIDERS.get(spec.provider)
    if builder is None:
        raise LLMError(
            f"Model '{key}' uses the provider '{spec.provider}', which is not available. "
            f"Available providers: {', '.join(sorted(PROVIDERS))}."
        )
    return builder(settings)
