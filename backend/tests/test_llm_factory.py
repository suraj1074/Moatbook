import json

import pytest

from app.config import Settings
from app.llm import PROVIDERS, LLMError, factory, make_llm


def test_unknown_model_is_a_clear_error(settings):
    with pytest.raises(LLMError, match="Unknown model 'nope'"):
        make_llm(settings, "nope")


def test_the_default_model_is_used_when_none_is_named(settings, monkeypatch):
    built = []
    monkeypatch.setitem(PROVIDERS, "bedrock", lambda s: built.append(s) or "client")
    assert make_llm(settings) == "client" and built == [settings]


def test_bedrock_gets_region_profile_and_thinking_from_settings(settings, monkeypatch):
    seen = {}

    class Recorder:
        def __init__(self, region, profile, show_thinking):
            seen.update(region=region, profile=profile, show_thinking=show_thinking)

    monkeypatch.setattr(factory, "BedrockLLM", Recorder)
    settings.aws_region, settings.aws_profile, settings.show_thinking = "eu-west-1", "work", False
    assert isinstance(make_llm(settings, "haiku"), Recorder)
    assert seen == {"region": "eu-west-1", "profile": "work", "show_thinking": False}


def test_a_model_on_a_missing_provider_names_the_options(settings):
    settings.models["gpt"] = settings.models["sonnet"].model_copy(update={"provider": "openai"})
    with pytest.raises(LLMError, match=r"provider 'openai'.*Available providers: bedrock"):
        make_llm(settings, "gpt")


def test_a_new_provider_is_one_registry_entry(settings, monkeypatch):
    settings.models["local"] = settings.models["sonnet"].model_copy(update={"provider": "fake"})
    monkeypatch.setitem(PROVIDERS, "fake", lambda s: "a fake client")
    assert make_llm(settings, "local") == "a fake client"


def test_switching_models_is_a_settings_change(monkeypatch):
    models = {"gpt": {"label": "GPT", "id": "gpt-x", "provider": "openai"}, "sonnet": {"label": "S", "id": "s"}}
    monkeypatch.setenv("MOATBOOK_MODELS", json.dumps(models))
    monkeypatch.setenv("MOATBOOK_DEFAULT_MODEL", "gpt")
    s = Settings(_env_file=None)
    assert s.default_model == "gpt" and s.models["gpt"].provider == "openai"
    assert s.models["sonnet"].provider == "bedrock"   # the default provider
