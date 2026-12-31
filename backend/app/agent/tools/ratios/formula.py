"""Formulas the model writes for ratios, checked and evaluated by code.

A formula is ordinary arithmetic over values read from the financial data, each written in square brackets:

    [Operating Profit] / [Sales]                              a margin
    [Sales] / [Sales @-1] - 1                                 growth on the previous period
    ([Sales] / [Sales @-5]) ** (1/5) - 1                      five-year compound growth
    [balance_sheet: Borrowings] / [balance_sheet: Reserves]   a value from another statement

`@-k` means k periods earlier. Allowed: numbers, + - * / **, parentheses, and abs(), min(), max(), avg().
Nothing else is evaluated, so a formula can do nothing but arithmetic.
"""
from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import Any

from app.agent.tools.base import ToolError

STATEMENTS = ("profit_loss", "balance_sheet", "cash_flow", "ratios", "quarterly")
MAX_EXPONENT = 20   # a safety limit, not a tuning knob: no ratio needs a larger power
TOKEN = re.compile(r"\[([^\[\]]*)\]")
SHIFT = re.compile(r"\s*@\s*([+-]?\d+)\s*$")
PLACEHOLDER = re.compile(r"_v(\d+)$")
FUNCTIONS = {"abs": abs, "min": min, "max": max, "avg": lambda *a: sum(a) / len(a)}
BINARY = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b, ast.Pow: lambda a, b: a**b}


@dataclass(frozen=True)
class Variable:
    statement: str | None   # None means the statement the ratio is based on
    label: str              # a row label of the data, such as "Operating Profit"
    shift: int              # 0 for the period itself, -1 for the one before, ...


@dataclass
class Formula:
    source: str
    variables: list[Variable]
    tree: ast.Expression

    def render(self, values: list[Any], show: Any) -> str:
        """The formula with each bracketed name replaced by its number, to show the workings."""
        it = iter(values)
        return TOKEN.sub(lambda _m: show(next(it)), self.source)


def parse(source: str, max_chars: int) -> Formula:
    source = (source or "").strip()
    if not source:
        raise ToolError("A ratio needs a formula.")
    if len(source) > max_chars:
        raise ToolError(f"The formula is longer than {max_chars} characters: {source[:40]!r}...")
    variables: list[Variable] = []

    def placeholder(match: re.Match) -> str:
        variables.append(_variable(match.group(1), source))
        return f" _v{len(variables) - 1} "

    expression = TOKEN.sub(placeholder, source)
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        raise ToolError(f"The formula could not be read: {source!r}. Write it as arithmetic, with row names in square brackets, for example [Operating Profit] / [Sales].") from None
    _check(tree.body, source)
    return Formula(source, variables, tree)


def _variable(text: str, source: str) -> Variable:
    body, shift = text.strip(), 0
    found = SHIFT.search(body)
    if found:
        shift, body = int(found.group(1)), body[: found.start()]
        if shift > 0:
            raise ToolError(f"{source!r}: @{shift} points to a future period. Use @-1 for the previous period.")
    statement = None
    head, colon, rest = body.partition(":")
    if colon and head.strip().lower() in STATEMENTS:
        statement, body = head.strip().lower(), rest
    label = " ".join(body.split())
    if not label:
        raise ToolError(f"Empty brackets in the formula {source!r}. Put a row name inside, for example [Sales].")
    return Variable(statement, label, shift)


def _check(node: ast.AST, source: str) -> None:
    """Allow only arithmetic. Everything else is refused before anything is evaluated."""
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise ToolError(f"Only numbers are allowed in a formula: {source!r}.")
    elif isinstance(node, ast.Name):
        if not PLACEHOLDER.match(node.id):
            raise ToolError(f"{node.id!r} in {source!r} is not a number. Write row names in square brackets, for example [Sales].")
    elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        _check(node.operand, source)
    elif isinstance(node, ast.BinOp) and type(node.op) in BINARY:
        _check(node.left, source)
        _check(node.right, source)
    elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCTIONS and node.args and not node.keywords:
        for arg in node.args:
            _check(arg, source)
    else:
        raise ToolError(f"{source!r} uses something a formula may not: only numbers, + - * / **, parentheses and abs, min, max, avg.")


def evaluate(formula: Formula, values: list[float]) -> float:
    """The formula's value. Raises ArithmeticError for a division by zero, an overflow, or a result that is not a real number."""
    return _eval(formula.tree.body, values)


def _eval(node: ast.AST, values: list[float]) -> float:
    if isinstance(node, ast.Constant):
        return float(node.value)
    if isinstance(node, ast.Name):
        return values[int(PLACEHOLDER.match(node.id).group(1))]  # type: ignore[union-attr]
    if isinstance(node, ast.UnaryOp):
        operand = _eval(node.operand, values)
        return -operand if isinstance(node.op, ast.USub) else operand
    if isinstance(node, ast.BinOp):
        left, right = _eval(node.left, values), _eval(node.right, values)
        if isinstance(node.op, ast.Pow) and abs(right) > MAX_EXPONENT:
            raise ArithmeticError(f"the power {right:g} is too large")
        result = BINARY[type(node.op)](left, right)
        if isinstance(result, complex):
            raise ArithmeticError("the result is not a real number")
        return result
    assert isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    return FUNCTIONS[node.func.id](*[_eval(a, values) for a in node.args])
