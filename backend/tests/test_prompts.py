import pytest

from app.agent import prompts, skills
from app.agent.skills import model_skills, read_bundled_file
from app.agent.tools import ToolError, ToolSession


def test_model_skills_come_from_files():
    names = set(model_skills())
    assert {"reassess", "first-look", "deep-dive"} <= names


def test_every_skill_has_a_description_and_text():
    for name, skill in model_skills().items():
        assert skill.description and len(skill.body) > 200, name


def test_system_prompt_lists_the_skills_and_leaves_no_placeholder():
    text = prompts.build_system_prompt()
    assert "{skills}" not in text
    for name in ("reassess", "first-look", "deep-dive"):
        assert f"- {name}:" in text
    assert "soft ask" in text.lower() and "write_file" in text and "propose_core_update" not in text
    # the approval rule stays in the main prompt: through reassess, write only after yes
    assert "only through the \"reassess\" skill" in text and "Never write thesis.md or tracking.md before the user has approved" in text


def test_the_main_prompt_does_not_carry_the_detailed_formats():
    text = prompts.build_system_prompt()
    assert "## Why it could work" not in text and "Q3FY26" not in text          # those live in the reassess skill
    assert len(text.split()) < 1600


def test_reassess_formats_define_real_period_columns_and_guidance_limits():
    text = read_bundled_file(model_skills()["reassess"], "formats.md")
    assert "Q3FY26" in text and "FY23" in text and "REAL periods" in text
    assert "1,000 words" in text and "12 key items" in text and "Consolidate" in text


def test_prompt_files_are_read_fresh_so_edits_apply_without_a_restart(tmp_path, monkeypatch):
    (tmp_path / "skills" / "mine").mkdir(parents=True)
    (tmp_path / "system.md").write_text("Base. {skills}")
    (tmp_path / "skills" / "mine" / "SKILL.md").write_text("---\nname: mine\ndescription: my own rule\n---\nbody " * 40)
    monkeypatch.setattr(prompts, "PROMPT_DIR", tmp_path)
    monkeypatch.setattr(skills, "SKILLS_DIR", tmp_path / "skills")
    assert "- mine: my own rule" in prompts.build_system_prompt()


def test_load_skill_tool(ws, settings):
    s = ToolSession(ws, settings)
    reassess = s.run("load_skill", {"name": "reassess"})
    assert "Step 5" in reassess and "Bundled files" in reassess and "formats.md" in reassess
    assert "Consolidate, do not accumulate" in s.run("load_skill", {"name": "reassess", "file": "formats.md"})
    with pytest.raises(ToolError, match="No bundled file"):
        s.run("load_skill", {"name": "reassess", "file": "../SKILL.md"})
    with pytest.raises(ToolError, match="No bundled file"):
        s.run("load_skill", {"name": "first-look", "file": "formats.md"})
    with pytest.raises(ToolError, match="No skill named"):
        s.run("load_skill", {"name": "nope"})
    names = {t["toolSpec"]["name"] for t in s.specs()}
    assert "load_skill" in names
    spec = next(t for t in s.specs() if t["toolSpec"]["name"] == "load_skill")
    assert "reassess" in spec["toolSpec"]["inputSchema"]["json"]["properties"]["name"]["enum"]


def test_reassess_instructions_keep_the_reply_short_and_free_of_scratch_work():
    text = model_skills()["reassess"].body
    assert "700 words" in text and "silently" in text and "never the unchanged parts" in text
    assert "length limit" in prompts.build_system_prompt()
