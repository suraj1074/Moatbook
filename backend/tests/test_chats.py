import json
import time

import pytest

from app import chats


def msgs(*texts):
    return [{"id": f"m{i}", "role": "user" if i % 2 == 0 else "assistant", "text": t, "streaming": False} for i, t in enumerate(texts)]


def test_create_list_get_update_delete(ws, settings):
    a = chats.create(ws, settings, "RRKABEL", "First look")
    chats.update(ws, settings, "RRKABEL", a["id"], messages=msgs("/first-look", "done"))
    time.sleep(1.1)
    b = chats.create(ws, settings, "RRKABEL", "  A   question\nabout margins  ")
    assert b["title"] == "A question about margins" and b["messages"] == []
    listing = chats.list_chats(ws, "RRKABEL")
    assert [c["id"] for c in listing] == [b["id"], a["id"]]            # newest activity first
    assert listing[1]["count"] == 2 and "messages" not in listing[0]
    time.sleep(1.1)
    chats.update(ws, settings, "RRKABEL", a["id"], messages=msgs("/first-look", "done", "more"))
    assert [c["id"] for c in chats.list_chats(ws, "RRKABEL")][0] == a["id"]   # saving moves it to the top
    full = chats.get(ws, "RRKABEL", a["id"])
    assert full["messages"][2]["text"] == "more" and full["title"] == "First look"
    chats.update(ws, settings, "RRKABEL", a["id"], title="Renamed")
    assert chats.get(ws, "RRKABEL", a["id"])["title"] == "Renamed"
    chats.delete(ws, "RRKABEL", a["id"])
    assert [c["id"] for c in chats.list_chats(ws, "RRKABEL")] == [b["id"]]


def test_chats_are_isolated_per_company_and_general(ws, settings):
    a = chats.create(ws, settings, "TCS", "tcs chat")
    chats.create(ws, settings, chats.GENERAL, "general chat")
    assert [c["title"] for c in chats.list_chats(ws, "TCS")] == ["tcs chat"]
    assert [c["title"] for c in chats.list_chats(ws, "INFY")] == []
    assert [c["title"] for c in chats.list_chats(ws, chats.GENERAL)] == ["general chat"]
    with pytest.raises(chats.ChatError, match="not found"):
        chats.get(ws, "INFY", a["id"])                                 # an id from another company does not resolve


@pytest.mark.parametrize("key", ["../x", "a/b", "", ".hidden", "x" * 60, "tcs"])
def test_bad_company_keys_are_rejected(ws, key, settings):
    with pytest.raises(chats.ChatError):
        chats.create(ws, settings, key, "t")


@pytest.mark.parametrize("cid", ["../../etc/passwd", "short", "ZZZZZZZZZZZZ", ""])
def test_bad_chat_ids_are_rejected(ws, cid):
    with pytest.raises(chats.ChatError):
        chats.get(ws, "TCS", cid)


def test_chat_files_are_hidden_from_the_tree_and_the_ai(ws, settings):
    ws.create_stock("TCS")
    c = chats.create(ws, settings, "TCS", "secret thoughts")
    chats.update(ws, settings, "TCS", c["id"], messages=msgs("hello"))
    assert (ws.root / ".chats" / "TCS" / f"{c['id']}.json").is_file()
    assert all(s["name"] != ".chats" for s in ws.tree()["stocks"])
    from app.workspace import WorkspaceError
    with pytest.raises(WorkspaceError):
        ws.resolve(f".chats/TCS/{c['id']}.json")


def test_size_cap_and_message_shape(ws, settings):
    settings.max_chat_mb = 1
    with pytest.raises(chats.ChatError, match="too large") as e:
        chats.update(ws, settings, "TCS", chats.create(ws, settings, "TCS", "big")["id"], messages=[{"text": "x" * 1_200_000}])
    assert e.value.status == 413
    with pytest.raises(chats.ChatError, match="list of objects"):
        chats.update(ws, settings, "TCS", chats.create(ws, settings, "TCS", "bad")["id"], messages=["not an object"])  # type: ignore[list-item]


def test_a_damaged_file_does_not_hide_the_others(ws, settings):
    good = chats.create(ws, settings, "TCS", "good")
    (ws.root / ".chats" / "TCS" / "aaaaaaaaaaaa.json").write_text("{ not json")
    assert [c["id"] for c in chats.list_chats(ws, "TCS")] == [good["id"]]
    with pytest.raises(chats.ChatError, match="could not be read"):
        chats.get(ws, "TCS", "aaaaaaaaaaaa")


def test_the_http_api_round_trip(client, ws):
    created = client.post("/api/chats/RRKABEL", json={"title": "First look"}).json()
    cid = created["id"]
    assert client.get("/api/chats/RRKABEL").json()["chats"][0]["title"] == "First look"
    saved = client.put(f"/api/chats/RRKABEL/{cid}", json={"messages": msgs("hi", "hello")}).json()
    assert saved["count"] == 2 and "messages" not in saved
    assert client.get(f"/api/chats/RRKABEL/{cid}").json()["messages"][1]["text"] == "hello"
    assert client.delete(f"/api/chats/RRKABEL/{cid}").json() == {"deleted": cid}
    assert client.get(f"/api/chats/RRKABEL/{cid}").status_code == 404
    assert client.put("/api/chats/RRKABEL/abcdef123456", json={"title": "x"}).status_code == 404


def test_the_http_api_validates_and_guards_origin(client):
    assert client.get("/api/chats/..%2F..").status_code in (400, 404)
    assert client.post("/api/chats/bad key", json={}).status_code == 400
    assert client.post("/api/chats/TCS", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/chats/TCS").json() == {"chats": []}
