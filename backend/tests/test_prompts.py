import pytest

from app.agent import prompts
from app.agent.registry import ToolSession
from app.agent.tools import ToolError


def test_topics_come_from_files_and_include_the_playbooks():
    names = set(prompts.topics())
    assert {"core-docs", "reassess", "first-look"} <= names
    assert not any(n.startswith("_") for n in names)          # internal playbooks are not offered


def test_every_topic_has_a_description_and_text():
    for name, (desc, text) in prompts.topics().items():
        assert desc and len(text) > 200, name


def test_system_prompt_lists_the_topics_and_leaves_no_placeholder():
    text = prompts.build_system_prompt()
    assert "{topics}" not in text
    for name in ("core-docs", "reassess", "first-look"):
        assert f"- {name}:" in text
    assert "soft ask" in text.lower() and "write_file" in text and "propose_core_update" not in text
    # the approval flow is a prompt rule: assessment in chat first, write only after yes
    assert "IN THE CHAT" in text and "Only after the user says yes" in text and "Never write thesis.md or tracking.md before the user has approved" in text


def test_the_main_prompt_does_not_carry_the_detailed_formats():
    text = prompts.build_system_prompt()
    assert "## Why it could work" not in text and "Q3FY26" not in text          # those live in core-docs, loaded on demand
    assert len(text.split()) < 1800


def test_core_docs_instructions_define_real_period_columns_and_guidance_limits():
    text = prompts.topic_text("core-docs")
    assert "Q3FY26" in text and "FY23" in text and "REAL periods" in text
    assert "1,000 words" in text and "12 key items" in text and "Consolidate" in text


def test_prompt_files_are_read_fresh_so_edits_apply_without_a_restart(tmp_path, monkeypatch):
    (tmp_path / "topics").mkdir()
    (tmp_path / "system.md").write_text("Base. {topics}")
    (tmp_path / "topics" / "mine.md").write_text("<!-- description: my own rule -->\nbody " * 40)
    monkeypatch.setattr(prompts, "PROMPT_DIR", tmp_path)
    monkeypatch.setattr(prompts, "TOPIC_DIR", tmp_path / "topics")
    assert "- mine: my own rule" in prompts.build_system_prompt()


def test_load_instructions_tool(ws, settings):
    s = ToolSession(ws, settings)
    assert "Consolidate, do not accumulate" in s.run("load_instructions", {"name": "core-docs"})
    with pytest.raises(ToolError, match="No instructions named"):
        s.run("load_instructions", {"name": "nope"})
    names = {t["toolSpec"]["name"] for t in s.specs()}
    assert "load_instructions" in names
    spec = next(t for t in s.specs() if t["toolSpec"]["name"] == "load_instructions")
    assert "core-docs" in spec["toolSpec"]["inputSchema"]["json"]["properties"]["name"]["enum"]


def test_reassess_instructions_keep_the_reply_short_and_free_of_scratch_work():
    text = prompts.topic_text("reassess")
    assert "700 words" in text and "silently" in text and "never the unchanged parts" in text
    assert "length limit" in prompts.build_system_prompt()
