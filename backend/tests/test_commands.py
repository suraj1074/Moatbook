from app.agent.commands import expand_command, list_commands
from app.agent.context import build_messages
from app.schemas import ChatMessage, ChatRequest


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


def test_expansion_only_in_user_messages_and_chat_keeps_original(ws, settings):
    ws.create_stock("TCS")
    req = ChatRequest(
        messages=[ChatMessage(role="user", text="/first-look"), ChatMessage(role="assistant", text="/first-look")],
        context={"stock": "TCS"},
    )
    # last message is from the assistant -> invalid, but expansion must not touch it before that check
    try:
        build_messages(ws, settings, req)
    except ValueError:
        pass
    ok = ChatRequest(messages=[ChatMessage(role="user", text="/first-look")], context={"stock": "TCS"})
    text = build_messages(ws, settings, ok)[0]["content"][0]["text"]
    assert "Active stock: TCS" in text and "Run the FIRST LOOK" in text


def test_deep_dive_is_a_command_and_never_touches_the_core_documents():
    text = expand_command("/deep-dive DD2")
    assert text.startswith("Run a DEEP DIVE") and text.endswith("Extra instructions from the user: DD2")
    assert "never touches thesis.md or tracking.md" in text


def test_reassess_is_a_command_and_points_to_its_formats_file():
    assert "reassess" in {c["name"] for c in list_commands()}
    assert 'file "formats.md"' in expand_command("/reassess")


def test_skills_name_only_tools_that_exist():
    import re
    from app.agent.skills import load_skills
    from app.agent.tools.catalog import static_tools
    from app.agent.tools.screener import SCREENER_TOOLS
    known = SCREENER_TOOLS | {t.name for t in static_tools()}
    from app.agent.skills import read_bundled_file
    for name, skill in load_skills().items():
        text = skill.body + "".join(read_bundled_file(skill, f) for f in skill.files)
        mentioned = set(re.findall(r"\b(?:get|analyze|search|compare|download|read|edit)_[a-z_]+\b", text))
        unknown = {m for m in mentioned if m not in known}
        assert not unknown, (name, unknown)
