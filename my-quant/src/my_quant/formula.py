"""以 std_key 为变量的公式语言 —— L3 指标与 L4 derived 证据共用同一套求值器。

period 一律写年份（如 "2025"）：利润表/现金流量表直接用年份取值，
资产负债表变量自动解析到该年年末时点（"2025-12-31"）。

strict=True（L4 门禁）遇缺失即抛错，让证据造假暴露出来；
strict=False（L3 指标）遇缺失返回 None，让指标缺一格而不是算出假比率。
"""

from __future__ import annotations

import ast

__all__ = ["FormulaError", "index_parsed", "evaluate"]


class FormulaError(Exception):
    pass


def index_parsed(parsed: dict) -> tuple[dict, dict]:
    """→ ({(statement, std_key, period): value}, {(statement, std_key): page})"""
    values: dict[tuple[str, str, str], float | None] = {}
    pages: dict[tuple[str, str], int] = {}
    for statement, payload in parsed["statements"].items():
        for item in payload["items"]:
            std_key = item["std_key"]
            if not std_key:
                continue
            pages.setdefault((statement, std_key), item["page"])
            for period, value in item["values"].items():
                values.setdefault((statement, std_key, period), value)
    return values, pages


def statement_of(std_key: str, pages: dict[tuple[str, str], int]) -> str:
    hits = sorted({statement for (statement, key) in pages if key == std_key})
    if not hits:
        raise FormulaError(f"parsed 里没有 std_key「{std_key}」")
    if len(hits) > 1:
        raise FormulaError(f"std_key「{std_key}」在多张表出现：{hits}，公式无法消歧")
    return hits[0]


def resolve_period(statement: str, period: str) -> str:
    year = period.split("-")[0]
    return f"{year}-12-31" if statement == "balance_sheet" else year


class _Evaluator(ast.NodeVisitor):
    """只支持 + - * / 与括号；不允许函数调用、属性、下标等一切可执行语法。"""

    def __init__(self, period: str, values: dict, pages: dict, strict: bool) -> None:
        self.period = period
        self.values = values
        self.pages = pages
        self.strict = strict

    def visit_Expression(self, node):  # noqa: N802
        return self.visit(node.body)

    def visit_BinOp(self, node):  # noqa: N802
        left, right = self.visit(node.left), self.visit(node.right)
        if left is None or right is None:
            return None
        if isinstance(node.op, ast.Add):
            return left + right
        if isinstance(node.op, ast.Sub):
            return left - right
        if isinstance(node.op, ast.Mult):
            return left * right
        if isinstance(node.op, ast.Div):
            if right == 0:
                if self.strict:
                    raise FormulaError("公式出现除以零")
                return None
            return left / right
        raise FormulaError(f"公式不支持的运算符 {type(node.op).__name__}")

    def visit_UnaryOp(self, node):  # noqa: N802
        operand = self.visit(node.operand)
        if operand is None:
            return None
        if isinstance(node.op, ast.USub):
            return -operand
        if isinstance(node.op, ast.UAdd):
            return operand
        raise FormulaError(f"公式不支持的一元运算符 {type(node.op).__name__}")

    def visit_Constant(self, node):  # noqa: N802
        if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
            raise FormulaError(f"公式只允许数字常量，出现 {node.value!r}")
        return float(node.value)

    def visit_Name(self, node):  # noqa: N802
        std_key = node.id
        try:
            statement = statement_of(std_key, self.pages)
        except FormulaError:
            if self.strict:
                raise
            return None
        period = resolve_period(statement, self.period)
        if (statement, std_key, period) not in self.values:
            if self.strict:
                raise FormulaError(f"parsed 里没有 {statement}.{std_key} 在 {period} 的值")
            return None
        value = self.values[(statement, std_key, period)]
        if value is None:
            if self.strict:
                raise FormulaError(f"{statement}.{std_key} 在 {period} 为空，不能进公式")
            return None
        return float(value)

    def generic_visit(self, node):
        raise FormulaError(f"公式出现不允许的语法节点 {type(node).__name__}")


def evaluate(
    formula: str, period: str, values: dict, pages: dict, *, strict: bool = True
) -> float | None:
    try:
        tree = ast.parse(formula, mode="eval")
    except SyntaxError as exc:
        raise FormulaError(f"公式语法错误：{formula}") from exc
    return _Evaluator(period, values, pages, strict).visit(tree)
