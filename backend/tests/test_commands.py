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


def test_playbook_names_only_tools_that_exist():
    from app.agent.tools.catalog import static_tools
    from app.agent.tools.screener import SCREENER_TOOLS

    body = expand_command("/first-look")
    import re
    mentioned = set(re.findall(r"\b(?:get|analyze|search|compare|download|read|edit)_[a-z_]+\b", body))
    known = SCREENER_TOOLS | {t.name for t in static_tools()}
    unknown = {m for m in mentioned if m not in known}
    assert not unknown, unknown
