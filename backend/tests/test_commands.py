from app.agent.commands import expand_command, list_commands


def test_playbooks_are_discovered_with_descriptions():
    cmds = {c["name"]: c["description"] for c in list_commands()}
    assert "first-look" in cmds and "deep dive" in cmds["first-look"].lower()


def test_expand_replaces_known_command_and_keeps_extra_words():
    out = expand_command("/first-look focus on cash conversion")
    assert out.startswith("Run the FIRST LOOK")
    assert out.endswith("Extra instructions from the user: focus on cash conversion")
    assert "<!--" not in out


def test_other_text_is_left_alone():
    for text in ("what is NIM?", "/unknown-thing", "see /first-look later", ""):
        assert expand_command(text) == text


def test_user_only_skills_are_not_commands_and_model_only_skills_are_not_offered():
    assert "core-docs" not in {c["name"] for c in list_commands()}      # user-invocable: false
    assert expand_command("/core-docs") == "/core-docs"


def test_skills_name_only_tools_that_exist():
    import re
    from app.agent.skills import load_skills
    from app.agent.tools.catalog import static_tools
    from app.agent.tools.screener import SCREENER_TOOLS
    known = SCREENER_TOOLS | {t.name for t in static_tools()}
    for name, skill in load_skills().items():
        mentioned = set(re.findall(r"\b(?:get|analyze|search|compare|download|read|edit)_[a-z_]+\b", skill.body))
        unknown = {m for m in mentioned if m not in known}
        assert not unknown, (name, unknown)
