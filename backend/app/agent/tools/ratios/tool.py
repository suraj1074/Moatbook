"""The ratio tools: the model decides which ratios matter and how they are defined; code does the arithmetic."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.agent.tools.base import EditResult, Tool, ToolContext, ToolError, tool_spec, whole_number
from app.agent.tools.edit import editable_path, make_diff
from app.agent.tools.ratios.formula import Formula, evaluate, parse
from app.agent.tools.ratios.series import BASIS, SECTIONS, Statement, period_name, statements, value_at
from app.config import Settings
from app.financials import load_snapshot
from app.workspace import write_atomic

UNITS = ("number", "percent", "times", "days", "rs_crore")
NOT_AVAILABLE = "n/a"

FORMULA_HELP = (
    "A formula is arithmetic over rows of the financial data, each row written in square brackets: "
    "[Operating Profit] / [Sales]. [Sales @-1] is the previous period, [Sales @-5] five periods earlier. "
    "A row of another statement is written [balance_sheet: Borrowings] (statements: profit_loss, balance_sheet, cash_flow, ratios, quarterly). "
    "Allowed: numbers, + - * / **, parentheses, abs(), min(), max(), avg(). "
    "Example, five-year compound growth: ([Sales] / [Sales @-5]) ** (1/5) - 1. Percentages are fractions: use unit percent and the value 0.12 shows as 12.0%."
)


def _ratio_properties(settings: Settings, with_text: bool) -> dict[str, Any]:
    item: dict[str, Any] = {
        "name": {"type": "string", "description": "The ratio's name, e.g. Operating margin."},
        "formula": {"type": "string", "description": "See the tool description."},
        "unit": {"type": "string", "enum": list(UNITS), "description": "How to show the result. percent for a fraction shown as %, times for 1.35x, days, rs_crore, or number."},
    }
    if with_text:
        item["definition"] = {"type": "string", "description": "The definition in plain words. Defaults to the formula."}
        item["why"] = {"type": "string", "description": "Why it matters for this company, one sentence."}
    return {
        "stock": {"type": "string", "description": "NSE symbol of an existing stock folder. Run refresh_financials first."},
        "ratios": {"type": "array", "items": {"type": "object", "properties": item, "required": ["name", "formula"]},
                   "description": f"At most {settings.ratio_max_items} ratios."},
        "basis": {"type": "string", "enum": list(BASIS), "description": "annual (default, years ending March) or quarterly."},
        "periods": {"type": "integer", "description": f"How many of the latest periods to compute. Default {settings.ratio_default_periods}, at most {settings.ratio_max_periods}."},
    }


@dataclass
class Ratio:
    name: str
    formula: Formula
    unit: str
    definition: str
    why: str


@dataclass
class Cell:
    text: str                  # what is shown: the value, or n/a
    workings: str = ""         # the formula with the numbers put in
    reason: str = ""           # why it is n/a


@dataclass
class Computed:
    symbol: str
    basis: str
    periods: list[str]         # period labels as in the data, e.g. Mar 2026
    names: list[str]           # the same, named: FY26
    ratios: list[Ratio]
    cells: list[list[Cell]]    # [ratio][period]
    fetched: str | None
    financial_type: str
    notes: list[str]


# ------------------------------------------------------------------------------------------ the engine


def _number(v: float) -> str:
    return f"{int(v):,}" if float(v).is_integer() else f"{v:,.2f}".rstrip("0").rstrip(".")


def _show(value: float, unit: str) -> str:
    if unit == "percent":
        return f"{value * 100:,.1f}%"
    if unit == "times":
        return f"{value:,.2f}x"
    if unit == "days":
        return f"{value:,.0f}"
    if unit == "rs_crore":
        return f"{value:,.0f}" if abs(value) >= 100 else f"{value:,.1f}"
    return _number(round(value, 2))


def _read_ratios(raw: Any, settings: Settings) -> list[Ratio]:
    if not isinstance(raw, list) or not raw:
        raise ToolError("ratios must be a non-empty list of {name, formula}.")
    if len(raw) > settings.ratio_max_items:
        raise ToolError(f"At most {settings.ratio_max_items} ratios in one call.")
    out = []
    for i, item in enumerate(raw, 1):
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not item["name"].strip():
            raise ToolError(f"Ratio {i}: each ratio needs a name and a formula.")
        unit = item.get("unit") or "number"
        if unit not in UNITS:
            raise ToolError(f"Ratio {i} ({item['name']}): unit must be one of {', '.join(UNITS)}.")
        formula = parse(item.get("formula", ""), settings.ratio_max_formula_chars)
        out.append(Ratio(item["name"].strip(), formula, unit, str(item.get("definition") or "").strip() or formula.source, str(item.get("why") or "").strip()))
    return out


def compute(ctx: ToolContext, stock: str, ratios: Any, basis: str = "annual", periods: Any = None) -> Computed:
    settings = ctx.settings
    symbol = ctx.ws.valid_stock((stock or "").strip().upper())
    if symbol is None:
        raise ToolError(f"There is no stock folder '{stock}'. Ask the user to add the company first.")
    if basis not in BASIS:
        raise ToolError(f"basis must be one of {', '.join(BASIS)}.")
    count = settings.ratio_default_periods if periods in (None, "") else whole_number(periods, "periods")
    if not 1 <= count <= settings.ratio_max_periods:
        raise ToolError(f"periods must be between 1 and {settings.ratio_max_periods}.")
    parsed = _read_ratios(ratios, settings)
    snapshot = load_snapshot(ctx.ws, symbol)
    if snapshot is None:
        raise ToolError(f"There is no financial data for {symbol} yet. Run refresh_financials first.")
    data = statements(snapshot)
    base = data.get(BASIS[basis])
    if base is None:
        raise ToolError(f"The {SECTIONS[BASIS[basis]]} data is missing (refresh_financials may have failed for it). Run it again.")
    labels = base.periods[-count:]
    cells = [[_cell(r, data, base, label, basis) for label in labels] for r in parsed]
    notes = _notes(parsed, data, base)
    financial_type = ""
    calls = ((snapshot.get("sections") or {}).get(SECTIONS[BASIS[basis]]) or {}).get("calls") or []
    if calls:
        financial_type = str((calls[0].get("data") or {}).get("financial_type") or "")
    return Computed(symbol, basis, labels, [period_name(p, basis) for p in labels], parsed, cells, snapshot.get("fetched"), financial_type, notes)


def _cell(ratio: Ratio, data: dict[str, Statement], base: Statement, label: str, basis: str) -> Cell:
    values: list[float] = []
    for var in ratio.formula.variables:
        statement = data.get(var.statement) if var.statement else base
        if statement is None:
            raise ToolError(f"{ratio.name}: the {SECTIONS.get(var.statement or '', var.statement)} data is not available.")
        if var.shift > 0:
            raise ToolError(f"{ratio.name}: @{var.shift} points to a future period. Use @-1 for the previous one.")
        at = base.periods.index(label) + var.shift
        v = value_at(statement, var.label, base.periods[at]) if at >= 0 else None
        if v is None:
            return Cell(NOT_AVAILABLE, reason=f"no {var.label} for {period_name(base.periods[at], basis) if at >= 0 else 'a period before the data starts'}")
        values.append(v)
    try:
        result = evaluate(ratio.formula, values)
    except ArithmeticError as exc:
        return Cell(NOT_AVAILABLE, reason=str(exc) if "division" not in str(exc) else "division by zero")
    return Cell(_show(result, ratio.unit), f"{ratio.formula.render(values, _number)} = {_show(result, ratio.unit)}")


def _notes(ratios: list[Ratio], data: dict[str, Statement], base: Statement) -> list[str]:
    used = {v.statement or base.key for r in ratios for v in r.formula.variables}
    return [
        f"{SECTIONS[k]} is stale: it was last refreshed on {data[k].fetched} ({data[k].stale})."
        for k in sorted(used) if k in data and data[k].stale
    ]


# ------------------------------------------------------------------------------------------ rendering


def _table(c: Computed, extended: bool) -> str:
    head = ["Ratio", *(["Definition"] if extended else []), *c.names, *(["Why it matters"] if extended else [])]
    lines = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for r, row in zip(c.ratios, c.cells):
        cells = [r.name, *([r.definition.replace("|", "/")] if extended else []), *[x.text for x in row], *([r.why.replace("|", "/")] if extended else [])]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def _workings(c: Computed) -> list[str]:
    latest = c.names[-1]
    out = []
    for r, row in zip(c.ratios, c.cells):
        cell = row[-1]
        out.append(f"- {r.name}: {cell.workings}" if cell.workings else f"- {r.name}: n/a ({cell.reason})")
    return [f"Workings, {latest}:", *out]


def _reasons(c: Computed) -> list[str]:
    seen = []
    for r, row in zip(c.ratios, c.cells):
        for name, cell in zip(c.names, row):
            if cell.reason and name != c.names[-1]:
                seen.append(f"- {r.name}, {name}: n/a ({cell.reason})")
    return seen


def _answer(c: Computed) -> str:
    kind = "annual" if c.basis == "annual" else "quarterly"
    out = [f"{c.symbol}, {kind} basis, data fetched {c.fetched}. Computed by code from the data behind financials/screener.md; copy these numbers, do not recompute them.", "", _table(c, False), ""]
    out += _workings(c)
    out += _reasons(c)
    out += [f"Note: {n}" for n in c.notes]
    return "\n".join(out)


def _document(c: Computed, notes: str) -> str:
    kind = "consolidated" if "consolidated" in c.financial_type.lower() else (c.financial_type or "as Screener reports")
    out = [
        f"# {c.symbol} - Custom ratios",
        "",
        f"Basis: {kind}, Rs crore unless a ratio says otherwise. Computed by the app from the Screener data behind financials/screener.md (fetched {c.fetched}); "
        "the numbers are not typed by the AI. Edits are overwritten the next time the ratios are saved.",
        "",
        _table(c, True),
        "",
        *_workings(c),
        *_reasons(c),
        *[f"Note: {n}" for n in c.notes],
    ]
    if notes.strip():
        out += ["", notes.strip()]
    return "\n".join(out) + "\n"


# ------------------------------------------------------------------------------------------ the tools


class CalculateRatios(Tool):
    name = "calculate_ratios"

    def spec(self, settings: Settings) -> dict:
        return tool_spec(
            self.name,
            "Compute ratios for a company from its financial data, exactly, by code. Use it for any calculation on the statements "
            "(margins, growth, CAGR, leverage, cash conversion, days) instead of calculating yourself. Nothing is written. " + FORMULA_HELP,
            _ratio_properties(settings, with_text=False), ["stock", "ratios"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        return _answer(compute(ctx, **args))


class SaveCustomRatios(Tool):
    name = "save_custom_ratios"

    def spec(self, settings: Settings) -> dict:
        props = _ratio_properties(settings, with_text=True)
        props["notes"] = {"type": "string", "description": "Optional Markdown added below the table: comparability warnings, ratios that need figures from documents (with their citations)."}
        return tool_spec(
            self.name,
            "Compute ratios (see calculate_ratios) and write the result as financials/custom-ratios.md: a table of the ratios with their definition, the latest periods, and why each matters, "
            "followed by the workings. The numbers come from code, so you never type them. It replaces the whole file, so include every ratio the file should hold. " + FORMULA_HELP,
            props, ["stock", "ratios"],
        )

    def run(self, ctx: ToolContext, args: dict[str, Any]) -> str:
        notes = str(args.pop("notes", "") or "")
        computed = compute(ctx, **args)
        path, rel = editable_path(ctx.ws, f"stocks/{computed.symbol}/financials/custom-ratios.md")
        before = path.read_text(encoding="utf-8", errors="replace") if path.exists() else None
        after = _document(computed, notes)
        write_atomic(path, after)
        diff, adds, dels = make_diff(rel, before or "", after, ctx.settings.edit_max_diff_lines)
        ctx.edits.append(EditResult(rel, f"Computed {len(computed.ratios)} ratios", diff, adds, dels, created=before is None))
        return f"Wrote {rel} with {len(computed.ratios)} ratios for {', '.join(computed.names)}.\n\n" + _answer(computed)
