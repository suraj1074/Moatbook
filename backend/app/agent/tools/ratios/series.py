"""The financial snapshot as series: which periods exist, what the rows are, and how periods are named."""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.agent.tools.base import ToolError

SECTIONS = {
    "profit_loss": "Profit & Loss", "balance_sheet": "Balance Sheet", "cash_flow": "Cash Flows",
    "ratios": "Ratios", "quarterly": "Quarterly Results",
}
BASIS = {"annual": "profit_loss", "quarterly": "quarterly"}   # the statement whose periods a ratio is computed for
MONTHS = {m: i for i, m in enumerate(["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}
QUARTER_OF_MONTH = {6: 1, 9: 2, 12: 3, 3: 4}   # Indian financial year: April to March


@dataclass
class Statement:
    key: str
    periods: list[str]
    rows: dict[str, list]        # normalised label -> values, one per period
    labels: dict[str, str]       # normalised label -> the label as written
    fetched: str | None          # the date the data was fetched
    stale: str | None            # why the last refresh did not update it, if it did not
    unit_note: str = ""


def _normal(label: str) -> str:
    return " ".join(str(label).lower().split())


def statements(snapshot: dict) -> dict[str, Statement]:
    """The statements of a snapshot that have data."""
    found: dict[str, Statement] = {}
    for key, section_name in SECTIONS.items():
        section = (snapshot.get("sections") or {}).get(section_name) or {}
        calls = section.get("calls") or []
        data = calls[0].get("data") if calls else None
        if not isinstance(data, dict):
            continue
        periods = data.get("years") or data.get("quarters")
        if not periods:
            continue
        rows, labels = {}, {}
        for row in data.get("rows") or []:
            norm = _normal(row.get("label", ""))
            if norm and norm not in rows:
                rows[norm], labels[norm] = row.get("values") or [], row["label"]
        found[key] = Statement(key, list(periods), rows, labels, section.get("fetched"), section.get("stale"), str(data.get("units") or ""))
    return found


def row_values(statement: Statement, label: str) -> list:
    norm = _normal(label)
    if norm not in statement.rows:
        available = ", ".join(sorted(statement.labels.values()))
        raise ToolError(f"There is no row '{label}' in {SECTIONS[statement.key]}. Rows there: {available}.")
    return statement.rows[norm]


def value_at(statement: Statement, label: str, period: str) -> float | None:
    """The number for a row in a period, or None when the period is not in this statement or the cell is empty."""
    if period not in statement.periods:
        return None
    values = row_values(statement, label)
    index = statement.periods.index(period)
    v = values[index] if index < len(values) else None
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def period_name(label: str, basis: str) -> str:
    """'Mar 2026' -> 'FY26' and 'Dec 2025' -> 'Q3FY26' (Indian financial year); anything else is shown as it is."""
    match = re.fullmatch(r"([A-Za-z]{3})\s+(\d{4})", label.strip())
    if not match or match.group(1).title() not in MONTHS:
        return label
    month, year = MONTHS[match.group(1).title()], int(match.group(2))
    if basis == "annual":
        return f"FY{year % 100:02d}" if month == 3 else label
    if month not in QUARTER_OF_MONTH:
        return label
    fy_end = year + (1 if month > 3 else 0)
    return f"Q{QUARTER_OF_MONTH[month]}FY{fy_end % 100:02d}"
