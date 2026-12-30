"""financials/screener.md: raw Screener data, fetched and rendered by code.

The model only asks for a refresh. It never types the numbers, so they cannot be mis-copied. The layout
follows the Screener company page, with Screener's own row labels. Rows the data tool derives itself
(growth rates, free cash flow, and similar) are left out; they belong in custom-ratios.md.
"""
from __future__ import annotations

import datetime as dt
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from app.workspace import Workspace, write_atomic

Call = Callable[[str, dict], dict]

SECTIONS = [
    "Top ratios", "Quarterly Results", "Profit & Loss", "Balance Sheet", "Cash Flows", "Ratios",
    "Shareholding Pattern", "Peer comparison",
]
DERIVED_PL = re.compile(r"growth|yoy", re.IGNORECASE)
SNAPSHOT_NAME = ".screener.json"
SNAPSHOT_VERSION = 1


@dataclass
class RefreshResult:
    path: str
    snapshot_path: str = ""
    fetched: list[str] = field(default_factory=list)
    failed: dict[str, str] = field(default_factory=dict)

    def summary(self) -> str:
        msg = f"Wrote {self.path} with {len(self.fetched)} of {len(SECTIONS)} sections fresh."
        if self.failed:
            msg += " Not refreshed (kept the previous text where there was one): " + "; ".join(f"{k} ({v})" for k, v in self.failed.items()) + "."
        return msg


# ---------------------------------------------------------------- formatting
def fmt(v) -> str:
    if v is None or v == "":
        return ""
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, (int, float)):
        if float(v).is_integer():
            return f"{int(v):,}"
        text = f"{v:,.2f}".rstrip("0").rstrip(".")
        return text
    return str(v).replace("|", "/").strip()


def table(first_col: str, periods: list[str], rows: list[tuple[str, list]], extra: dict[str, list] | None = None) -> str:
    cols = [first_col, *periods, *(extra or {}).keys()]
    out = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for label, values in rows:
        cells = [label, *[fmt(v) for v in values]]
        for ev in (extra or {}).values():
            cells.append(fmt(ev.get(label)) if isinstance(ev, dict) else "")
        out.append("| " + " | ".join(cells) + " |")
    return "\n".join(out)


def _rows(data: dict, drop: Callable[[str], bool] = lambda _l: False) -> list[tuple[str, list]]:
    return [(r["label"], r["values"]) for r in data.get("rows", []) if not drop(r["label"])]


# ---------------------------------------------------------------- sections
def _top_ratios(call: Call, symbol: str) -> str:
    d = call("get_company_overview", {"symbol": symbol})
    kr = d.get("key_ratios") or {}
    rows = [
        ("Market Cap ₹ Cr", kr.get("Market Cap")),
        ("Current Price ₹", d.get("current_price")),
        ("52-week High ₹", d.get("52_week_high")),
        ("52-week Low ₹", d.get("52_week_low")),
        ("Stock P/E", kr.get("Stock P/E")),
        ("Book Value ₹", kr.get("Book Value")),
        ("Dividend Yield %", kr.get("Dividend Yield")),
        ("ROCE %", kr.get("ROCE")),
        ("ROE %", kr.get("ROE")),
        ("Face Value ₹", kr.get("Face Value")),
    ]
    body = "| Metric | Value |\n|---|---|\n" + "\n".join(f"| {k} | {fmt(v)} |" for k, v in rows)
    fresh = d.get("price_freshness")
    note = f"\nPrice: {fresh}" if isinstance(fresh, str) else ""
    return body + note


def _quarterly(call: Call, symbol: str) -> str:
    d = call("get_quarterly_results", {"symbol": symbol})
    return table("", d["quarters"], _rows(d, lambda label: bool(DERIVED_PL.search(label))))


def _annual(call: Call, symbol: str, years: int, statement: str, drop: Callable[[str], bool], with_ttm: bool = False) -> str:
    d = call("get_financials", {"symbol": symbol, "statement": statement, "years": years})
    rows = _rows(d, drop)
    extra = {"TTM": d.get("ttm") or {}} if with_ttm and d.get("ttm") else None
    return table("", d["years"], rows, extra)


def _ratios(call: Call, symbol: str, years: int) -> str:
    d = call("get_financials", {"symbol": symbol, "statement": "ratios", "years": years})
    sources = d.get("row_sources") or {}
    not_screener = lambda label: bool(sources) and "screener" not in str(sources.get(label, "screener")).lower()  # noqa: E731
    return table("", d["years"], _rows(d, not_screener))


def _shareholding(call: Call, symbol: str) -> str:
    d = call("get_shareholding_pattern", {"symbol": symbol})
    out = table("", d["quarters"], _rows(d))
    pledge = (d.get("pledge") or {}).get("status")
    if pledge:
        out += f"\n\nPromoter pledge (Screener's analysis): {str(pledge).replace('_', ' ')}"
    return out


def _peers(call: Call, symbol: str) -> str:
    d = call("get_peer_comparison", {"symbol": symbol})
    for key in ("peers", "companies", "rows", "table"):
        items = d.get(key)
        if isinstance(items, list) and items and isinstance(items[0], dict):
            cols = list(items[0].keys())
            body = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
            body += ["| " + " | ".join(fmt(it.get(c)) for c in cols) + " |" for it in items]
            return "\n".join(body)
    raise ValueError("unexpected peer table shape")


def _builders(symbol: str, years: int) -> dict[str, Callable[[Call], str]]:
    """Section name -> a function that, given a way to call the data service, returns the section's Markdown."""
    return {
        "Top ratios": lambda call: _top_ratios(call, symbol),
        "Quarterly Results": lambda call: _quarterly(call, symbol),
        "Profit & Loss": lambda call: _annual(call, symbol, years, "profit_loss", lambda l: bool(DERIVED_PL.search(l)), with_ttm=True),
        "Balance Sheet": lambda call: _annual(call, symbol, years, "balance_sheet", lambda _l: False),
        "Cash Flows": lambda call: _annual(call, symbol, years, "cash_flow", lambda l: l == "Free Cash Flow" or l.startswith("CFO/")),
        "Ratios": lambda call: _ratios(call, symbol, years),
        "Shareholding Pattern": lambda call: _shareholding(call, symbol),
        "Peer comparison": lambda call: _peers(call, symbol),
    }


def _recording(call: Call, calls: list[dict]) -> Call:
    """The same call, but every answer is also kept (in `calls`) for the snapshot."""

    def record(name: str, args: dict) -> dict:
        data = call(name, args)
        calls.append({"tool": name, "args": args, "data": data})
        return data

    return record


def _existing_sections(text: str | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if not text:
        return out
    current, buf = None, []
    for line in text.splitlines():
        if line.startswith("## "):
            if current:
                out[current] = "\n".join(buf).strip()
            current, buf = line[3:].strip(), []
        elif current:
            buf.append(line)
    if current:
        out[current] = "\n".join(buf).strip()
    return out


# ---------------------------------------------------------------- the raw snapshot
def snapshot_path(ws: Workspace, symbol: str) -> Path:
    return ws.root / "stocks" / symbol / "financials" / SNAPSHOT_NAME


def load_snapshot(ws: Workspace, symbol: str) -> dict | None:
    """The raw data behind screener.md: {"symbol", "fetched", "sections": {name: {"fetched", "stale", "calls": [...]}}}.
    None if there is none yet or it cannot be read."""
    try:
        data = json.loads(snapshot_path(ws, symbol).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("version") == SNAPSHOT_VERSION else None


# ---------------------------------------------------------------- entry point
def refresh(ws: Workspace, call: Call, symbol: str, years: int, today: str | None = None) -> RefreshResult:
    """Write financials/screener.md and the raw snapshot behind it. `years` is how many years of annual statements to include."""
    today = today or dt.date.today().isoformat()
    path = ws.root / "stocks" / symbol / "financials" / "screener.md"
    old = _existing_sections(path.read_text(encoding="utf-8") if path.is_file() else None)
    previous = (load_snapshot(ws, symbol) or {}).get("sections", {})
    result = RefreshResult(ws.rel(path), ws.rel(snapshot_path(ws, symbol)))
    sections: dict[str, dict] = {}
    parts = [
        f"# {symbol} - Screener data",
        "",
        f"Source: Screener.in, consolidated unless stated. ₹ crore unless a label says otherwise. Fetched {today}.",
        "Written by the app from the data tools; edits are overwritten on refresh. Growth rates and free cash flow are not Screener rows, so they are in custom-ratios.md.",
        "",
    ]
    for name, build in _builders(symbol, years).items():
        calls: list[dict] = []
        try:
            body = build(_recording(call, calls))
            result.fetched.append(name)
            sections[name] = {"fetched": today, "stale": None, "calls": calls}
        except Exception as exc:  # noqa: BLE001 - one failing section must not lose the others
            reason = str(exc)[:80] or type(exc).__name__
            result.failed[name] = reason
            body = old.get(name) or f"Not available: {reason}."
            if old.get(name):
                previous_text = re.sub(r"^_Stale:[^\n]*\n\n", "", old[name])
                body = f"_Stale: not refreshed on {today} ({reason})._\n\n{previous_text}"
            kept = previous.get(name) or {"fetched": None, "calls": []}
            sections[name] = {"fetched": kept.get("fetched"), "stale": reason, "calls": kept.get("calls", [])}
        parts += [f"## {name}", body, ""]
    write_atomic(path, "\n".join(parts))
    snapshot = {"version": SNAPSHOT_VERSION, "symbol": symbol, "fetched": today, "source": "Screener.in via screener-mcp", "sections": sections}
    write_atomic(snapshot_path(ws, symbol), json.dumps(snapshot, ensure_ascii=False, indent=1))
    return result
