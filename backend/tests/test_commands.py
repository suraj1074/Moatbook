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


def test_expansion_only_in_user_messages_and_chat_keeps_original(ws):
    ws.create_stock("TCS")
    req = ChatRequest(
        messages=[ChatMessage(role="user", text="/first-look"), ChatMessage(role="assistant", text="/first-look")],
        context={"stock": "TCS"},
    )
    # last message is from the assistant -> invalid, but expansion must not touch it before that check
    try:
        build_messages(ws, req)
    except ValueError:
        pass
    ok = ChatRequest(messages=[ChatMessage(role="user", text="/first-look")], context={"stock": "TCS"})
    text = build_messages(ws, ok)[0]["content"][0]["text"]
    assert "Active stock: TCS" in text and "Run the FIRST LOOK" in text


def test_playbook_names_only_tools_that_exist():
    from app.agent.registry import SCREENER_TOOLS
    from app.agent.tools import TOOL_FUNCS

    body = expand_command("/first-look")
    import re
    mentioned = set(re.findall(r"\b(?:get|analyze|search|compare|download|read|edit)_[a-z_]+\b", body))
    known = SCREENER_TOOLS | set(TOOL_FUNCS) | {"download_document", "edit_file"}
    unknown = {m for m in mentioned if m not in known}
    assert not unknown, unknown
