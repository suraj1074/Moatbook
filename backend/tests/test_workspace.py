import io
import os

import pytest

from app.workspace import Workspace, WorkspaceError


def test_ensure_creates_workspace(tmp_path):
    ws = Workspace(tmp_path / "new" / "ws")
    ws.ensure()
    assert (ws.root / "stocks").is_dir()
    assert (ws.root / "README.md").is_file()


def test_create_stock_makes_folders_and_templates(ws):
    assert ws.create_stock(" hdfcbank ") == "HDFCBANK"
    base = ws.root / "stocks" / "HDFCBANK"
    for name in ("financials", "sources", "research"):
        assert (base / name).is_dir()
    for name in ("annual-reports", "concalls", "presentations", "announcements", "credit-ratings", "other"):
        assert (base / "sources" / name).is_dir()
    assert "HDFCBANK" in (base / "thesis.md").read_text()
    assert (base / "tracking.md").is_file()


@pytest.mark.parametrize("bad", ["", "../x", "a/b", ".hidden", "A B", "x" * 40])
def test_create_stock_rejects_bad_symbols(ws, bad):
    with pytest.raises(WorkspaceError):
        ws.create_stock(bad)


def test_create_stock_twice_conflicts(ws):
    ws.create_stock("TCS")
    with pytest.raises(WorkspaceError) as e:
        ws.create_stock("TCS")
    assert e.value.status == 409


def test_symbols_with_ampersand_and_dash(ws):
    assert ws.create_stock("m&m") == "M&M"
    assert ws.create_stock("bajaj-auto") == "BAJAJ-AUTO"


@pytest.mark.parametrize("bad", ["../etc/passwd", "stocks/../../x", "/etc/passwd", "~/x", "stocks/.hidden", "a\x00b"])
def test_resolve_rejects_escapes(ws, bad):
    with pytest.raises(WorkspaceError):
        ws.resolve(bad, must_exist=False)


def test_resolve_rejects_symlink_escape(ws, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("x")
    os.symlink(outside, ws.root / "stocks" / "link")
    with pytest.raises(WorkspaceError):
        ws.resolve("stocks/link/secret.txt")
    # and the tree does not list it
    assert all(s["name"] != "link" for s in ws.tree()["stocks"])


def test_valid_stock_blocks_traversal(ws):
    ws.create_stock("TCS")
    assert ws.valid_stock("TCS") == "TCS"
    assert ws.valid_stock("..") is None
    assert ws.valid_stock("../..") is None
    assert ws.valid_stock("NOPE") is None


def test_tree_pins_thesis_and_tracking_then_orders_folders(ws):
    ws.create_stock("TCS")
    (ws.root / "stocks" / "TCS" / "zzz.md").write_text("x")
    names = [c["name"] for c in ws.tree()["stocks"][0]["children"]]
    assert names[:2] == ["thesis.md", "tracking.md"]
    assert names[-1] == "zzz.md"
    assert ws.tree()["stocks"][0]["is_stock"] is True


def test_tree_hides_dotfiles(ws):
    ws.create_stock("TCS")
    (ws.root / "stocks" / "TCS" / ".DS_Store").write_text("x")
    names = [c["name"] for c in ws.tree()["stocks"][0]["children"]]
    assert ".DS_Store" not in names


def test_upload_saves_and_dedupes(ws):
    ws.create_stock("TCS")
    p1 = ws.save_upload("stocks/TCS/filings", "AR 2025.pdf", io.BytesIO(b"%PDF-1"), 1000)
    p2 = ws.save_upload("stocks/TCS/filings", "AR 2025.pdf", io.BytesIO(b"%PDF-2"), 1000)
    assert p1 == "stocks/TCS/filings/AR 2025.pdf"
    assert p2 == "stocks/TCS/filings/AR 2025 (1).pdf"
    assert (ws.root / p1).read_bytes() == b"%PDF-1"
    assert not list((ws.root / "stocks/TCS/filings").glob(".upload-*"))


def test_upload_creates_new_subfolder_inside_stock(ws):
    ws.create_stock("TCS")
    p = ws.save_upload("stocks/TCS/broker-notes", "n.pdf", io.BytesIO(b"x"), 1000)
    assert p == "stocks/TCS/broker-notes/n.pdf"


@pytest.mark.parametrize("target", ["", "stocks", "README", "stocks/NOPE/filings", "../x", "stocks/TCS/../../x"])
def test_upload_rejects_wrong_targets(ws, target):
    ws.create_stock("TCS")
    with pytest.raises(WorkspaceError):
        ws.save_upload(target, "a.pdf", io.BytesIO(b"x"), 1000)


@pytest.mark.parametrize("name", ["a.exe", "noext", ".hidden.pdf", "", "../../evil.sh"])
def test_upload_rejects_bad_names(ws, name):
    ws.create_stock("TCS")
    with pytest.raises(WorkspaceError):
        ws.save_upload("stocks/TCS/filings", name, io.BytesIO(b"x"), 1000)


def test_upload_strips_directories_from_filename(ws):
    ws.create_stock("TCS")
    p = ws.save_upload("stocks/TCS/filings", "../../a.pdf", io.BytesIO(b"x"), 1000)
    assert p == "stocks/TCS/filings/a.pdf"


def test_upload_size_limit_removes_partial(ws):
    ws.create_stock("TCS")
    with pytest.raises(WorkspaceError) as e:
        ws.save_upload("stocks/TCS/filings", "big.pdf", io.BytesIO(b"x" * 5000), 1000)
    assert e.value.status == 413
    assert list((ws.root / "stocks/TCS/filings").iterdir()) == []


def test_read_text_rejects_pdf(ws):
    ws.create_stock("TCS")
    (ws.root / "stocks/TCS/sources/a.pdf").write_bytes(b"%PDF")
    with pytest.raises(WorkspaceError) as e:
        ws.read_text("stocks/TCS/sources/a.pdf")
    assert e.value.status == 415
def test_uploads_default_to_sources_other_and_respect_a_chosen_folder(ws):
    import io
    ws.create_stock("TCS")
    for target in ("stocks/TCS", "stocks/TCS/sources"):
        assert ws.save_upload(target, "a.pdf", io.BytesIO(b"%PDF"), 10_000).startswith("stocks/TCS/sources/other/a")
    assert ws.save_upload("stocks/TCS/sources/concalls", "b.pdf", io.BytesIO(b"%PDF"), 10_000) == "stocks/TCS/sources/concalls/b.pdf"
