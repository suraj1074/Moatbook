import json

import pytest

from app.agent import context
from app.agent.tools import ToolError
from app.workspace import WorkspaceError
from tests.conftest import FakeMcp

KNOWN = {"search_company": json.dumps({"status": "ok", "data": {"results": [{"symbol": "KEI", "name": "KEI Industries"}]}})}


def names(nodes):
    return [n["name"] for n in nodes]


# ------------------------------------------------------------------------------------------ the workspace
def test_a_new_peer_gets_a_folder_without_thesis_and_tracking(ws):
    ws.create_stock("POLYCAB")
    assert ws.add_peer("polycab", "kei", "KEI Industries") == ("KEI", True)
    base = ws.root / "stocks" / "KEI"
    assert (base / "sources" / "concalls").is_dir() and (base / "research").is_dir()
    assert not (base / "thesis.md").exists() and not (base / "tracking.md").exists()
    assert ws.peers_of("POLYCAB") == ["KEI"] and ws.peer_subjects("KEI") == ["POLYCAB"]


def test_the_explorer_lists_a_reference_peer_under_its_company_only(ws):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI")
    tree = ws.tree()["stocks"]
    assert names(tree) == ["POLYCAB"]
    assert names(tree[0]["peers"]) == ["KEI"] and tree[0]["peers"][0]["is_peer"] and tree[0]["peers"][0]["is_stock"]
    assert ".peer-of.json" not in json.dumps(tree)   # the marker is hidden


def test_a_peer_of_two_companies_shows_under_both_and_is_one_folder(ws):
    ws.create_stock("POLYCAB")
    ws.create_stock("HAVELLS")
    ws.add_peer("POLYCAB", "KEI")
    assert ws.add_peer("HAVELLS", "KEI") == ("KEI", False)
    tree = {n["name"]: n for n in ws.tree()["stocks"]}
    assert names(tree["POLYCAB"]["peers"]) == ["KEI"] and names(tree["HAVELLS"]["peers"]) == ["KEI"]
    assert ws.peer_subjects("KEI") == ["POLYCAB", "HAVELLS"]


def test_an_existing_stock_is_linked_and_stays_at_the_top(ws):
    ws.create_stock("POLYCAB")
    ws.create_stock("KEI")
    assert ws.add_peer("POLYCAB", "KEI") == ("KEI", False)
    tree = ws.tree()["stocks"]
    assert names(tree) == ["KEI", "POLYCAB"] and "peers" not in tree[0] and "peers" not in tree[1]
    assert ws.peers_of("POLYCAB") == ["KEI"] and ws.peer_subjects("KEI") == []


def test_adding_the_same_peer_again_changes_nothing(ws):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI")
    assert ws.add_peer("POLYCAB", "KEI") == ("KEI", False)
    assert ws.peers_of("POLYCAB") == ["KEI"]


def test_the_peer_limit_is_enforced_and_fewer_is_fine(ws):
    ws.create_stock("POLYCAB")
    for symbol in ("A1", "A2", "A3"):
        ws.add_peer("POLYCAB", symbol, max_peers=3)
    with pytest.raises(WorkspaceError, match="already has 3 peers") as e:
        ws.add_peer("POLYCAB", "A4", max_peers=3)
    assert e.value.status == 409 and not (ws.root / "stocks" / "A4").exists()
    assert ws.add_peer("POLYCAB", "A1", max_peers=3) == ("A1", False)   # one already there is not a new peer


@pytest.mark.parametrize("subject, peer", [("NOPE", "KEI"), ("POLYCAB", "../x"), ("POLYCAB", ""), ("POLYCAB", "polycab")])
def test_bad_peers_are_refused(ws, subject, peer):
    ws.create_stock("POLYCAB")
    with pytest.raises(WorkspaceError):
        ws.add_peer(subject, peer)


def test_a_reference_peer_cannot_have_peers_of_its_own(ws):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI")
    with pytest.raises(WorkspaceError, match="reference peer"):
        ws.add_peer("KEI", "HAVELLS")


def test_promoting_a_peer_makes_it_a_stock_of_its_own(ws):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI", "KEI Industries")
    ws.promote_peer("KEI")
    assert names(ws.tree()["stocks"]) == ["KEI", "POLYCAB"]
    assert "Company: KEI Industries" in (ws.root / "stocks/KEI/thesis.md").read_text()
    assert (ws.root / "stocks/KEI/tracking.md").is_file()
    assert ws.peers_of("POLYCAB") == ["KEI"] and ws.peer_subjects("KEI") == []
    with pytest.raises(WorkspaceError):
        ws.promote_peer("KEI")


def test_adding_a_company_that_is_a_reference_peer_promotes_it(ws):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI")
    assert ws.create_stock("KEI") == "KEI"
    assert (ws.root / "stocks/KEI/thesis.md").is_file() and ws.peer_subjects("KEI") == []


def test_a_peer_whose_company_is_gone_is_shown_at_the_top(ws):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI")
    import shutil
    shutil.rmtree(ws.root / "stocks" / "POLYCAB")
    assert names(ws.tree()["stocks"]) == ["KEI"]


def test_a_broken_marker_is_ignored(ws):
    ws.create_stock("POLYCAB")
    ws.create_stock("KEI")
    (ws.root / "stocks/KEI/.peer-of.json").write_text("{not json")
    assert ws.peers_of("POLYCAB") == [] and names(ws.tree()["stocks"]) == ["KEI", "POLYCAB"]


# ----------------------------------------------------------------------------------------------- the tool
def test_add_peer_tool_checks_the_symbol_then_makes_the_folder(session_factory, ws):
    mcp = FakeMcp(KNOWN)
    s = session_factory(mcp)
    out = s.run("add_peer", {"stock": "POLYCAB", "peer": "kei"})
    assert "Made the reference folder stocks/KEI" in out and "1 of at most 5" in out
    assert ("search_company", {"query": "KEI"}) in mcp.calls
    assert ws.peers_of("POLYCAB") == ["KEI"] and s.changed == ["stocks/KEI"]
    assert "KEI Industries" in (ws.root / "stocks/KEI/.peer-of.json").read_text()


def test_add_peer_tool_refuses_a_symbol_the_data_service_does_not_know(session_factory, ws):
    with pytest.raises(ToolError, match="no company with the symbol 'KAI'"):
        session_factory(FakeMcp(KNOWN)).run("add_peer", {"stock": "POLYCAB", "peer": "KAI"})
    assert not (ws.root / "stocks/KAI").exists()


def test_add_peer_tool_needs_the_data_service_for_a_new_folder(session_factory):
    with pytest.raises(ToolError, match="data service is not available"):
        session_factory(None).run("add_peer", {"stock": "POLYCAB", "peer": "KEI"})


def test_add_peer_tool_links_an_existing_folder_without_the_data_service(session_factory, ws):
    ws.create_stock("KEI")
    out = session_factory(None).run("add_peer", {"stock": "POLYCAB", "peer": "KEI"})
    assert "already exists" in out and ws.peers_of("POLYCAB") == ["KEI"]


def test_add_peer_tool_reports_the_limit(session_factory, settings, ws):
    settings.peers_max = 1
    s = session_factory(FakeMcp(KNOWN))
    s.run("add_peer", {"stock": "POLYCAB", "peer": "KEI"})
    ws.create_stock("HAVELLS")
    with pytest.raises(ToolError, match="already has 1 peers"):
        s.run("add_peer", {"stock": "POLYCAB", "peer": "HAVELLS"})


def test_add_peer_tool_needs_an_existing_company(session_factory):
    with pytest.raises(ToolError, match="no stock folder 'TCS'"):
        session_factory(FakeMcp(KNOWN)).run("add_peer", {"stock": "TCS", "peer": "KEI"})


# ------------------------------------------------------------------------------------------- the context
def test_context_names_the_peers_of_the_active_stock(ws, settings):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI")
    assert "Peers of POLYCAB with their own folders: KEI" in context.build_context_block(ws, settings, "POLYCAB", None)
    assert "KEI is a reference peer of POLYCAB" in context.build_context_block(ws, settings, "KEI", None)


# ----------------------------------------------------------------------------------------------- the API
def test_tree_and_promote_endpoints(client, ws):
    ws.create_stock("POLYCAB")
    ws.add_peer("POLYCAB", "KEI")
    stocks = client.get("/api/tree").json()["stocks"]
    assert [s["name"] for s in stocks] == ["POLYCAB"] and stocks[0]["peers"][0]["name"] == "KEI"
    assert client.post("/api/stocks/KEI/promote").status_code == 200
    assert [s["name"] for s in client.get("/api/tree").json()["stocks"]] == ["KEI", "POLYCAB"]
    assert client.post("/api/stocks/KEI/promote").status_code == 409
    assert client.post("/api/stocks/POLYCAB/promote").status_code == 409


# ------------------------------------------------------------------------------------------------ the skills
def test_the_skills_keep_the_peer_rules():
    from app.agent.skills import model_skills
    deep, first = model_skills()["deep-dive"].body, model_skills()["first-look"].body
    assert "STOP and ask the user before any peer work" in deep and "add_peer" in deep and "a cap, not a target" in deep
    assert "Never mark a peer confirmed" in first and "makes no peer folder" in first


def test_the_tree_lists_every_peer_symbol_of_a_company(ws):
    ws.create_stock("POLYCAB")
    ws.create_stock("HAVELLS")
    ws.add_peer("POLYCAB", "KEI")        # a reference folder: also listed under peers
    ws.add_peer("POLYCAB", "HAVELLS")    # a company of its own: only linked
    node = ws.tree()["stocks"][1]
    assert node["name"] == "POLYCAB" and node["peer_symbols"] == ["HAVELLS", "KEI"]
    assert [p["name"] for p in node["peers"]] == ["KEI"]
