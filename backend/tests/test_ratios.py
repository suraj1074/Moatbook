import json

import pytest

from app import financials as fin
from app.agent.tools import ToolError, ToolSession
from app.agent.tools.ratios.formula import evaluate, parse
from app.agent.tools.ratios.series import period_name, statements

YEARS = ["Mar 2023", "Mar 2024", "Mar 2025", "Mar 2026"]


def snapshot_data(stale_balance=None):
    def section(tool, data, stale=None):
        return {"fetched": "2026-12-30", "stale": stale, "calls": [{"tool": tool, "args": {"symbol": "ACME"}, "data": data}]}

    return {
        "version": 1, "symbol": "ACME", "fetched": "2026-12-30", "source": "test",
        "sections": {
            "Profit & Loss": section("get_financials", {
                "financial_type": "consolidated", "years": YEARS,
                "rows": [
                    {"label": "Sales", "values": [1000.0, 1200.0, 1500.0, 1800.0]},
                    {"label": "Operating Profit", "values": [100.0, 150.0, 180.0, 270.0]},
                    {"label": "Net Profit", "values": [60.0, 80.0, 90.0, 0.0]},
                    {"label": "Interest", "values": [10.0, 0.0, 20.0, 30.0]},
                ]}),
            "Balance Sheet": section("get_financials", {
                "years": ["Mar 2024", "Mar 2025", "Mar 2026", "Sep 2026"],
                "rows": [
                    {"label": "Borrowings", "values": [200.0, 300.0, 450.0, 500.0]},
                    {"label": "Reserves", "values": [800.0, 900.0, 1000.0, 1100.0]},
                ]}, stale_balance),
            "Cash Flows": section("get_financials", {"years": YEARS, "rows": [{"label": "Cash from Operating Activity", "values": [50.0, None, 120.0, 200.0]}]}),
            "Quarterly Results": section("get_quarterly_results", {
                "quarters": ["Dec 2025", "Mar 2026", "Jun 2026", "Sep 2026"],
                "rows": [{"label": "Sales", "values": [400.0, 440.0, 460.0, 500.0]}, {"label": "Operating Profit", "values": [40.0, 48.0, 50.0, 60.0]}]}),
        },
    }


@pytest.fixture
def acme(ws):
    ws.create_stock("ACME")
    fin.snapshot_path(ws, "ACME").write_text(json.dumps(snapshot_data()))
    return ws


def run(ws, settings, name, **args):
    return ToolSession(ws, settings).run(name, {"stock": "ACME", **args})


def ratios(*items):
    return [{"unit": "number", **i} for i in items]


MARGIN = {"name": "Operating margin", "formula": "[Operating Profit] / [Sales]", "unit": "percent"}
GROWTH = {"name": "Sales growth", "formula": "[Sales] / [Sales @-1] - 1", "unit": "percent"}


# ------------------------------------------------------------------ the formula language
def f(source):
    return parse(source, 300)


def test_arithmetic_and_precedence():
    assert evaluate(f("1 + 2 * 3"), []) == 7
    assert evaluate(f("(1 + 2) * 3 - 4 / 2"), []) == 7
    assert evaluate(f("-[Sales] + 10"), [4.0]) == 6
    assert evaluate(f("2 ** 3"), []) == 8


def test_row_names_in_brackets_are_read_with_their_statement_and_shift():
    formula = f("[Sales @-1] + [balance_sheet: Borrowings] + [cash_flow:Cash from Operating Activity @-2]")
    assert [(v.statement, v.label, v.shift) for v in formula.variables] == [
        (None, "Sales", -1), ("balance_sheet", "Borrowings", 0), ("cash_flow", "Cash from Operating Activity", -2)]


def test_functions_and_compound_growth():
    assert evaluate(f("max(1, 5, 3) - min(4, 2) + abs(-1) + avg(2, 4)"), []) == 5 - 2 + 1 + 3
    cagr = evaluate(f("([Sales] / [Sales @-3]) ** (1/3) - 1"), [1800.0, 1000.0])
    assert round(cagr, 4) == round(1.8 ** (1 / 3) - 1, 4)


@pytest.mark.parametrize("source", [
    "__import__('os').system('x')", "open('/etc/passwd')", "[Sales] if 1 else 2", "[Sales][0]", "lambda: 1",
    "'text'", "True", "[Sales] and 1", "[Sales] < 2", "sum([Sales])", "abs()", "abs(x=1)", "[Sales].real", "Sales / 2",
])
def test_anything_but_arithmetic_is_refused(source):
    with pytest.raises(ToolError):
        f(source)


def test_a_bare_name_is_explained():
    with pytest.raises(ToolError, match="square brackets"):
        f("Sales / 2")


@pytest.mark.parametrize("source, message", [("", "needs a formula"), ("[]", "Empty brackets"), ("1 +", "could not be read"), ("x" * 400, "longer than")])
def test_bad_formulas_say_what_is_wrong(source, message):
    with pytest.raises(ToolError, match=message):
        f(source)


def test_arithmetic_problems_are_reported_not_crashed():
    with pytest.raises(ArithmeticError):
        evaluate(f("1 / [Sales]"), [0.0])
    with pytest.raises(ArithmeticError):
        evaluate(f("(-8) ** 0.5"), [])
    with pytest.raises(ArithmeticError, match="too large"):
        evaluate(f("2 ** 100"), [])


def test_workings_put_the_numbers_into_the_formula():
    formula = f("[Sales] / [Sales @-1] - 1")
    assert formula.render([1800.0, 1500.0], lambda v: f"{v:,.0f}") == "1,800 / 1,500 - 1"


# ------------------------------------------------------------------ periods and rows
@pytest.mark.parametrize("label, basis, name", [
    ("Mar 2026", "annual", "FY26"), ("Mar 2009", "annual", "FY09"), ("Sep 2026", "annual", "Sep 2026"),
    ("Jun 2025", "quarterly", "Q1FY26"), ("Sep 2025", "quarterly", "Q2FY26"), ("Dec 2024", "quarterly", "Q3FY25"),
    ("Mar 2026", "quarterly", "Q4FY26"), ("TTM", "annual", "TTM"), ("Jul 2025", "quarterly", "Jul 2025"),
])
def test_periods_are_named_as_indian_financial_years(label, basis, name):
    assert period_name(label, basis) == name


def test_statements_are_read_from_the_snapshot():
    data = statements(snapshot_data())
    assert set(data) == {"profit_loss", "balance_sheet", "cash_flow", "quarterly"}
    assert data["quarterly"].periods[-1] == "Sep 2026" and data["profit_loss"].labels["sales"] == "Sales"


# ------------------------------------------------------------------ calculate_ratios
def test_a_margin_and_a_growth_over_three_years(acme, settings):
    out = run(acme, settings, "calculate_ratios", ratios=ratios(MARGIN, GROWTH))
    lines = out.splitlines()
    assert "| Ratio | FY24 | FY25 | FY26 |" in lines
    assert "| Operating margin | 12.5% | 12.0% | 15.0% |" in lines
    assert "| Sales growth | 20.0% | 25.0% | 20.0% |" in lines
    assert "Workings, FY26:" in lines and "- Operating margin: 270 / 1,800 = 15.0%" in lines
    assert "- Sales growth: 1,800 / 1,500 - 1 = 20.0%" in lines
    assert "copy these numbers, do not recompute" in lines[0]


def test_values_come_from_the_exact_data_not_from_text(acme, settings):
    out = run(acme, settings, "calculate_ratios", ratios=ratios({"name": "Leverage", "formula": "[balance_sheet: Borrowings] / [balance_sheet: Reserves]", "unit": "times"}), periods=2)
    assert "| Leverage | 0.33x | 0.45x |" in out   # FY25 300/900, FY26 450/1000; Sep 2026 is not an annual period of the basis


def test_a_missing_value_is_n_a_with_the_reason(acme, settings):
    out = run(acme, settings, "calculate_ratios", ratios=ratios({"name": "Cash conversion", "formula": "[cash_flow: Cash from Operating Activity] / [Net Profit]", "unit": "times"}), periods=4)
    lines = out.splitlines()
    assert "| Cash conversion | 0.83x | n/a | 1.33x | n/a |" in lines     # FY24 has no cash flow value, FY26 has zero net profit
    assert any("FY24" in l and "no Cash from Operating Activity" in l for l in lines)


def test_division_by_zero_is_n_a_not_an_error(acme, settings):
    out = run(acme, settings, "calculate_ratios", ratios=ratios({"name": "Interest cover", "formula": "[Operating Profit] / [Interest]", "unit": "times"}), periods=3)
    assert "| Interest cover | n/a | 9.00x | 9.00x |" in out and "division by zero" in out


def test_the_first_period_has_no_previous_one(acme, settings):
    out = run(acme, settings, "calculate_ratios", ratios=ratios(GROWTH), periods=4)
    assert "| Sales growth | n/a | 20.0% | 25.0% | 20.0% |" in out and "a period before the data starts" in out


def test_quarterly_basis_uses_quarter_names(acme, settings):
    out = run(acme, settings, "calculate_ratios", basis="quarterly", ratios=ratios({"name": "Margin", "formula": "[Operating Profit] / [Sales]", "unit": "percent"}), periods=2)
    assert "| Ratio | Q1FY27 | Q2FY27 |" in out and "| Margin | 10.9% | 12.0% |" in out


def test_an_unknown_row_lists_the_rows_there_are(acme, settings):
    with pytest.raises(ToolError, match=r"no row 'Revenue' in Profit & Loss. Rows there: Interest, Net Profit, Operating Profit, Sales"):
        run(acme, settings, "calculate_ratios", ratios=ratios({"name": "x", "formula": "[Revenue] / 2"}))


def test_a_stale_statement_is_flagged(ws, settings):
    ws.create_stock("ACME")
    fin.snapshot_path(ws, "ACME").write_text(json.dumps(snapshot_data(stale_balance="Screener.in returned HTTP 405")))
    out = run(ws, settings, "calculate_ratios", ratios=ratios({"name": "Debt", "formula": "[balance_sheet: Borrowings]"}))
    assert "Note: Balance Sheet is stale" in out and "HTTP 405" in out
    assert "stale" not in run(ws, settings, "calculate_ratios", ratios=ratios(MARGIN))


@pytest.mark.parametrize("args, message", [
    ({"stock": "NOPE", "ratios": ratios(MARGIN)}, "no stock folder"),
    ({"ratios": []}, "non-empty list"),
    ({"ratios": [{"name": "x"}]}, "needs a formula"),
    ({"ratios": [{"formula": "1"}]}, "needs a name"),
    ({"ratios": ratios(MARGIN), "basis": "weekly"}, "basis must be"),
    ({"ratios": ratios(MARGIN), "periods": 0}, "between 1 and 10"),
    ({"ratios": ratios(MARGIN), "periods": "many"}, "whole number"),
    ({"ratios": [{"name": "x", "formula": "1", "unit": "parsecs"}]}, "unit must be"),
    ({"ratios": ratios({"name": "x", "formula": "[Sales @1]"})}, "future period"),
    ({"ratios": ratios({"name": "x", "formula": "[quarterly: Sales]"}), "basis": "annual"}, None),
])
def test_bad_requests_get_a_clear_message(acme, settings, args, message):
    args = {"stock": "ACME", **args}
    if message is None:   # a row of the quarterly statement used in an annual ratio: its periods do not match, so n/a rather than an error
        out = ToolSession(acme, settings).run("calculate_ratios", args)
        assert "n/a" in out
        return
    with pytest.raises(ToolError, match=message):
        ToolSession(acme, settings).run("calculate_ratios", args)


def test_no_data_yet_asks_for_a_refresh(ws, settings):
    ws.create_stock("ACME")
    with pytest.raises(ToolError, match="Run refresh_financials first"):
        run(ws, settings, "calculate_ratios", ratios=ratios(MARGIN))


def test_the_limits_come_from_settings(acme, settings):
    settings.ratio_default_periods, settings.ratio_max_periods, settings.ratio_max_items = 2, 3, 1
    assert "| Ratio | FY25 | FY26 |" in run(acme, settings, "calculate_ratios", ratios=ratios(MARGIN))
    with pytest.raises(ToolError, match="between 1 and 3"):
        run(acme, settings, "calculate_ratios", ratios=ratios(MARGIN), periods=4)
    with pytest.raises(ToolError, match="At most 1 ratios"):
        run(acme, settings, "calculate_ratios", ratios=ratios(MARGIN, GROWTH))
    settings.ratio_max_formula_chars = 20
    with pytest.raises(ToolError, match="longer than 20"):
        run(acme, settings, "calculate_ratios", ratios=ratios({"name": "x", "formula": "[Operating Profit] / [Sales]"}))


def test_calculating_writes_nothing(acme, settings):
    s = ToolSession(acme, settings)
    s.run("calculate_ratios", {"stock": "ACME", "ratios": ratios(MARGIN)})
    assert not s.edits and not s.changed and not (acme.root / "stocks/ACME/financials/custom-ratios.md").exists()


# ------------------------------------------------------------------ save_custom_ratios
def test_the_ratios_are_written_as_a_document_the_model_never_types(acme, settings):
    s = ToolSession(acme, settings)
    out = s.run("save_custom_ratios", {"stock": "ACME", "notes": "FY24 interest includes a one-off.", "ratios": ratios(
        {**MARGIN, "definition": "Operating profit as a share of sales", "why": "Shows pricing power"}, GROWTH)})
    text = (acme.root / "stocks/ACME/financials/custom-ratios.md").read_text()
    lines = text.splitlines()
    assert lines[0] == "# ACME - Custom ratios"
    assert "Basis: consolidated" in text and "fetched 2026-12-30" in text and "not typed by the AI" in text
    assert "| Ratio | Definition | FY24 | FY25 | FY26 | Why it matters |" in lines
    assert "| Operating margin | Operating profit as a share of sales | 12.5% | 12.0% | 15.0% | Shows pricing power |" in lines
    assert "| Sales growth | [Sales] / [Sales @-1] - 1 | 20.0% | 25.0% | 20.0% |  |" in lines     # definition defaults to the formula
    assert "- Operating margin: 270 / 1,800 = 15.0%" in lines and text.rstrip().endswith("FY24 interest includes a one-off.")
    assert out.startswith("Wrote stocks/ACME/financials/custom-ratios.md with 2 ratios for FY24, FY25, FY26.")


def test_saving_shows_the_user_a_diff_and_replaces_the_file(acme, settings):
    s = ToolSession(acme, settings)
    s.run("save_custom_ratios", {"stock": "ACME", "ratios": ratios(MARGIN)})
    s.run("save_custom_ratios", {"stock": "ACME", "ratios": ratios(GROWTH)})
    assert [e.path for e in s.edits] == ["stocks/ACME/financials/custom-ratios.md"] * 2
    assert s.edits[0].created and not s.edits[1].created and s.edits[1].deletions > 0
    text = (acme.root / "stocks/ACME/financials/custom-ratios.md").read_text()
    assert "Sales growth" in text and "Operating margin" not in text      # the second call replaced the first


def test_a_pipe_in_text_cannot_break_the_table(acme, settings):
    ToolSession(acme, settings).run("save_custom_ratios", {"stock": "ACME", "ratios": ratios({**MARGIN, "why": "a | b"})})
    assert "a / b" in (acme.root / "stocks/ACME/financials/custom-ratios.md").read_text()


def test_a_failed_call_leaves_the_existing_file_alone(acme, settings):
    s = ToolSession(acme, settings)
    s.run("save_custom_ratios", {"stock": "ACME", "ratios": ratios(MARGIN)})
    before = (acme.root / "stocks/ACME/financials/custom-ratios.md").read_text()
    with pytest.raises(ToolError):
        s.run("save_custom_ratios", {"stock": "ACME", "ratios": ratios({"name": "bad", "formula": "[Nope]"})})
    assert (acme.root / "stocks/ACME/financials/custom-ratios.md").read_text() == before


def test_the_model_sees_both_tools_and_the_formula_help(settings):
    from app.agent.tools.catalog import static_tools
    specs = {t.name: t.spec(settings)["toolSpec"] for t in static_tools()}
    for name in ("calculate_ratios", "save_custom_ratios"):
        assert "[Operating Profit] / [Sales]" in specs[name]["description"] and "@-1" in specs[name]["description"]
    assert "replaces the whole file" in specs["save_custom_ratios"]["description"]
    assert "Nothing is written" in specs["calculate_ratios"]["description"]
    assert "At most 20 ratios" in json.dumps(specs["calculate_ratios"]["inputSchema"])
