import pytest

from app import migrate as mg
from tests.conftest import FakeLLM
from tests.samples import ASSESSMENT, THESIS, TRACKING

OLD_THESIS = """# RRKABEL - Investment thesis

Version: v1 · Last updated: 2026-12-27

## Business snapshot
- Cable maker [stocks/RRKABEL/calls/RRKABEL-concall-Q2FY27.pdf p.5].

## Change log
| Date | Change | Source |
|------|--------|--------|
| 2026-12-27 | First-look draft | first-look-2026-12-27.md |
"""


@pytest.fixture
def old_stock(ws, make_pdf):
    base = ws.root / "stocks" / "RRKABEL"
    for d in ("calls", "filings", "presentations", "data", "journal", "research"):
        (base / d).mkdir(parents=True)
    make_pdf(base / "calls/RRKABEL-concall-Q2FY27.pdf", ["call"])
    make_pdf(base / "filings/RRKABEL-AR-FY26.pdf", ["ar"])
    (base / "journal/.DS_Store").write_text("junk")
    (base / "thesis.md").write_text(OLD_THESIS)
    (base / "risks.md").write_text("| Risk |\n|--|\n| Copper | see [stocks/RRKABEL/filings/RRKABEL-AR-FY26.pdf p.229] |\n")
    (base / "hypotheses.md").write_text("H1 [stocks/RRKABEL/calls/RRKABEL-concall-Q2FY27.pdf p.5,7]\n")
    (base / "deep-dives.md").write_text("- [ ] get deck -> stocks/RRKABEL/presentations/\n")
    (base / "research/first-look-2026-12-27.md").write_text("see [stocks/RRKABEL/calls/RRKABEL-concall-Q2FY27.pdf p.9] and stocks/RRKABEL/deep-dives.md\n")
    return ws


def test_restructure_moves_files_into_the_new_layout(old_stock):
    r = mg.restructure(old_stock, "RRKABEL")
    base = old_stock.root / "stocks/RRKABEL"
    assert sorted(p.name for p in (base / "sources").iterdir()) == ["announcements", "annual-reports", "concalls", "other", "presentations"]
    assert (base / "sources/annual-reports/RRKABEL-AR-FY26.pdf").exists()
    assert (base / "sources/concalls/RRKABEL-concall-Q2FY27.pdf").exists()
    assert sorted(p.name for p in base.iterdir()) == ["financials", "research", "risks.md", "sources", "thesis.md"]
    assert (base / "research/hypotheses.md").exists() and (base / "research/deep-dives.md").exists()
    assert len(r.moved) >= 4 and any("journal" in x for x in r.removed)


def test_cited_paths_are_rewritten_everywhere(old_stock):
    mg.restructure(old_stock, "RRKABEL")
    base = old_stock.root / "stocks/RRKABEL"
    assert "stocks/RRKABEL/sources/concalls/RRKABEL-concall-Q2FY27.pdf p.5" in (base / "thesis.md").read_text()
    assert "stocks/RRKABEL/sources/annual-reports/RRKABEL-AR-FY26.pdf p.229" in (base / "risks.md").read_text()
    assert "stocks/RRKABEL/sources/concalls/RRKABEL-concall-Q2FY27.pdf p.5,7" in (base / "research/hypotheses.md").read_text()
    assert "-> stocks/RRKABEL/sources/presentations/" in (base / "research/deep-dives.md").read_text()
    fl = (base / "research/first-look-2026-12-27.md").read_text()
    assert "stocks/RRKABEL/sources/concalls/RRKABEL-concall-Q2FY27.pdf p.9" in fl and "stocks/RRKABEL/research/deep-dives.md" in fl
    for md in base.rglob("*.md"):
        text = md.read_text()
        assert "RRKABEL/calls/" not in text and "RRKABEL/filings/" not in text and "RRKABEL/presentations/" not in text, md


def test_cited_files_exist_after_the_move(old_stock):
    import re
    mg.restructure(old_stock, "RRKABEL")
    base = old_stock.root / "stocks/RRKABEL"
    for md in base.rglob("*.md"):
        for path in re.findall(r"(stocks/RRKABEL/sources/[^\s\]]+?\.pdf)", md.read_text()):
            assert (old_stock.root / path).exists(), path


def test_restructure_is_idempotent(old_stock):
    mg.restructure(old_stock, "RRKABEL")
    snapshot = {str(p.relative_to(old_stock.root)): p.read_bytes() for p in old_stock.root.rglob("*") if p.is_file()}
    r = mg.restructure(old_stock, "RRKABEL")
    assert not r.moved and not r.rewritten
    assert snapshot == {str(p.relative_to(old_stock.root)): p.read_bytes() for p in old_stock.root.rglob("*") if p.is_file()}


def test_name_collisions_keep_both_files(old_stock, make_pdf):
    base = old_stock.root / "stocks/RRKABEL"
    make_pdf(base / "filings/RRKABEL-concall-Q2FY27.pdf", ["different file, same name"])
    mg.restructure(old_stock, "RRKABEL")
    assert sorted(p.name for p in (base / "sources/concalls").iterdir()) == ["RRKABEL-concall-Q2FY27 (1).pdf", "RRKABEL-concall-Q2FY27.pdf"]
    assert [p.name for p in (base / "sources/annual-reports").iterdir()] == ["RRKABEL-AR-FY26.pdf"]


def test_loose_files_in_journal_or_data_are_kept_in_research(old_stock):
    base = old_stock.root / "stocks/RRKABEL"
    (base / "journal/2026-11-01.md").write_text("my note")
    (base / "data/export.csv").write_text("a,b")
    mg.restructure(old_stock, "RRKABEL")
    assert (base / "research/2026-11-01.md").read_text() == "my note"
    assert (base / "research/export.csv").exists()
    assert not (base / "journal").exists() and not (base / "data").exists()


def test_old_thesis_versions_folder_becomes_archived_thesis(old_stock):
    base = old_stock.root / "stocks/RRKABEL"
    (base / "thesis-versions").mkdir()
    (base / "thesis-versions/thesis-v1-2026-01-01.md").write_text("old")
    (base / "research/x.md").write_text("see stocks/RRKABEL/thesis-versions/thesis-v1-2026-01-01.md")
    mg.restructure(old_stock, "RRKABEL")
    assert (base / "archived_thesis/thesis-v1-2026-01-01.md").read_text() == "old"
    assert "stocks/RRKABEL/archived_thesis/thesis-v1-2026-01-01.md" in (base / "research/x.md").read_text()


def test_backup_is_a_full_copy_next_to_the_workspace(old_stock):
    target = mg.backup_workspace(old_stock)
    assert target.parent == old_stock.root.parent and ".backup-" in target.name
    assert (target / "stocks/RRKABEL/calls/RRKABEL-concall-Q2FY27.pdf").exists()


def test_conversion_writes_both_documents_and_removes_the_old_risk_file(old_stock, settings):
    mg.restructure(old_stock, "RRKABEL")
    llm = FakeLLM([
        [{"toolUse": {"toolUseId": "1", "name": "write_file", "input": {"path": "stocks/RRKABEL/thesis.md", "content": THESIS, "summary": "Converted"}}},
         {"toolUse": {"toolUseId": "2", "name": "write_file", "input": {"path": "stocks/RRKABEL/tracking.md", "content": TRACKING, "summary": "Converted"}}}],
        [{"text": "Done."}],
    ])
    logs = []
    wrote = mg.convert_documents(old_stock, "RRKABEL", llm, settings, None, logs.append)
    base = old_stock.root / "stocks/RRKABEL"
    assert set(wrote) == {"stocks/RRKABEL/thesis.md", "stocks/RRKABEL/tracking.md"}
    assert "W&C grows 1.5x market" in (base / "thesis.md").read_text()
    assert "W&C EBITDA margin" in (base / "tracking.md").read_text()
    assert not (base / "risks.md").exists()
    first_message = llm.calls[0]["messages"][0]["content"][0]["text"]            # the model was shown the old documents
    assert "<old_thesis>" in first_message and "Cable maker" in first_message and "Copper" in first_message
    assert "do not pause for approval" in first_message


def test_conversion_fails_loudly_when_the_documents_were_not_written(old_stock, settings):
    mg.restructure(old_stock, "RRKABEL")
    llm = FakeLLM([[{"text": "I could not do it."}]])
    with pytest.raises(RuntimeError, match="did not write both"):
        mg.convert_documents(old_stock, "RRKABEL", llm, settings, None, lambda _m: None)
    assert "Cable maker" in (old_stock.root / "stocks/RRKABEL/thesis.md").read_text()
    assert (old_stock.root / "stocks/RRKABEL/risks.md").exists()


def test_unknown_stock_is_rejected(old_stock, settings):
    with pytest.raises(ValueError):
        mg.migrate(old_stock, "NOPE", None, settings, None, backup=False)
def test_source_folder_is_chosen_from_the_name():
    pick = mg.source_folder_for
    assert pick("RRKABEL-AR-FY26.pdf") == "annual-reports"
    assert pick("Annual_Report_2025.pdf") == "annual-reports"
    assert pick("RRKABEL-concall-Q2FY27.pdf") == "concalls"
    assert pick("Q2 earnings call transcript.pdf") == "concalls"
    assert pick("RRKABEL-presentation-Q2FY27.pdf") == "presentations"
    assert pick("RRKABEL-announcement-GST-SCN-Aug-2026.pdf") == "announcements"
    assert pick("random-scan.pdf") == "other"
@pytest.fixture
def flat_stock(ws, make_pdf):
    ws.create_stock("RRKABEL")
    base = ws.root / "stocks/RRKABEL/sources"
    for n in ("RRKABEL-AR-FY26.pdf", "RRKABEL-concall-Q2FY27.pdf", "scan.pdf"):
        make_pdf(base / n, ["x"])
    (ws.root / "stocks/RRKABEL/thesis.md").write_text("see [stocks/RRKABEL/sources/RRKABEL-concall-Q2FY27.pdf p.5] and [stocks/RRKABEL/sources/scan.pdf p.1]")
    chats = ws.root / ".chats/RRKABEL"
    chats.mkdir(parents=True)
    (chats / "abc.json").write_text('{"text": "[stocks/RRKABEL/sources/RRKABEL-AR-FY26.pdf p.2]"}')
    return ws
def test_organise_files_loose_documents_and_fixes_citations(flat_stock):
    r = mg.organise_sources(flat_stock, "RRKABEL")
    base = flat_stock.root / "stocks/RRKABEL/sources"
    assert (base / "annual-reports/RRKABEL-AR-FY26.pdf").exists() and (base / "concalls/RRKABEL-concall-Q2FY27.pdf").exists()
    assert (base / "other/scan.pdf").exists()
    assert not [p for p in base.iterdir() if p.is_file()]
    thesis = (flat_stock.root / "stocks/RRKABEL/thesis.md").read_text()
    assert "sources/concalls/RRKABEL-concall-Q2FY27.pdf p.5" in thesis and "sources/other/scan.pdf p.1" in thesis
    assert "annual-reports/RRKABEL-AR-FY26.pdf" in (flat_stock.root / ".chats/RRKABEL/abc.json").read_text()
    assert any("scan.pdf" in n for n in r.notes)
def test_organise_is_idempotent(flat_stock):
    mg.organise_sources(flat_stock, "RRKABEL")
    again = mg.organise_sources(flat_stock, "RRKABEL")
    assert not again.moved and not again.rewritten
