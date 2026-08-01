"""L3 指标层：从 parsed 的三张表确定性推导比率与同比，只算不评价好坏。

**刻意不写回 parsed_<code>.json**：findings 用 parsed 文件的 sha256 锁定分析新鲜度
（见 schemas/findings.schema.json 的 parsed_sha256），一旦把 metrics 灌回去，
哈希改变会让所有既有 findings 被判为陈旧分析；parsed.schema.json 的
additionalProperties:false 也不接受多出来的 metrics 字段。
所以 L3 是纯函数，L5 出图与 L6 汇编各自在内存里调用。

指标缺任一输入时值为 None（不是 0），下游出图必须跳过而不是画成零柱。
"""

from __future__ import annotations

from .formula import evaluate, index_parsed

# (name, unit, formula) —— formula 变量是 std_key，period 传年份
# 周转天数一律用期末余额：只有两期数据、拿不到平均余额，绝对水平会略偏高，但两期同口径可比。
METRICS: list[tuple[str, str, str]] = [
    # 盈利能力
    ("gross_margin", "%", "(total_operating_revenue - operating_cost) / total_operating_revenue * 100"),
    ("operating_margin", "%", "operating_profit / total_operating_revenue * 100"),
    ("net_margin", "%", "net_profit / total_operating_revenue * 100"),
    ("net_margin_to_parent", "%", "net_profit_attributable_to_parent / total_operating_revenue * 100"),
    ("total_cost_ratio", "%", "total_operating_cost / total_operating_revenue * 100"),
    ("selling_expense_ratio", "%", "selling_expenses / total_operating_revenue * 100"),
    ("admin_expense_ratio", "%", "admin_expenses / total_operating_revenue * 100"),
    ("rd_expense_ratio", "%", "rd_expenses / total_operating_revenue * 100"),
    ("roe_to_parent", "%", "net_profit_attributable_to_parent / equity_attributable_to_parent * 100"),
    ("roa", "%", "net_profit / total_assets * 100"),
    ("effective_tax_rate", "%", "income_tax_expense / total_profit * 100"),
    ("non_core_profit_ratio", "%", "(other_income + investment_income - finance_expenses) / total_profit * 100"),
    ("minority_income_ratio", "%", "minority_interest_income / net_profit * 100"),
    # 营运资本
    ("dso_ar", "天", "accounts_receivable / total_operating_revenue * 365"),
    ("dso_broad", "天", "(accounts_receivable + notes_receivable + receivables_financing) / total_operating_revenue * 365"),
    ("dio", "天", "inventories / operating_cost * 365"),
    ("dpo", "天", "(accounts_payable + notes_payable) / operating_cost * 365"),
    (
        "ccc",
        "天",
        "accounts_receivable / total_operating_revenue * 365"
        " + inventories / operating_cost * 365"
        " - (accounts_payable + notes_payable) / operating_cost * 365",
    ),
    # 杠杆与流动性
    ("debt_ratio", "%", "total_liabilities / total_assets * 100"),
    ("current_ratio", "倍", "total_current_assets / total_current_liabilities"),
    (
        "quick_ratio",
        "倍",
        "(total_current_assets - inventories) / total_current_liabilities",
    ),
    (
        "interest_bearing_debt",
        "元",
        "short_term_borrowings + non_current_liabilities_due_within_one_year"
        " + long_term_borrowings + bonds_payable + lease_liabilities",
    ),
    (
        "net_cash",
        "元",
        "cash_and_equivalents + trading_financial_assets - short_term_borrowings"
        " - non_current_liabilities_due_within_one_year - long_term_borrowings"
        " - bonds_payable - lease_liabilities",
    ),
    ("minority_equity_ratio", "%", "minority_interests / total_equity * 100"),
    # 现金流质量
    ("ocf_to_net_profit", "倍", "net_cash_from_operating / net_profit"),
    ("ocf_to_revenue", "%", "net_cash_from_operating / total_operating_revenue * 100"),
    ("cash_collection_ratio", "%", "cash_from_sales / total_operating_revenue * 100"),
    ("cash_payment_ratio", "%", "cash_paid_for_goods / operating_cost * 100"),
    ("free_cash_flow", "元", "net_cash_from_operating - capital_expenditure"),
    ("capex_to_revenue", "%", "capital_expenditure / total_operating_revenue * 100"),
    ("restricted_cash_gap", "元", "cash_and_equivalents - cash_at_end"),
    ("restricted_cash_ratio", "%", "(cash_and_equivalents - cash_at_end) / cash_and_equivalents * 100"),
    # 资产效率
    ("asset_turnover", "倍", "total_operating_revenue / total_assets"),
    ("fixed_asset_turnover", "倍", "total_operating_revenue / fixed_assets"),
    ("provisions_to_revenue", "%", "provisions / total_operating_revenue * 100"),
]

# 出图与报告要看的同比增速：这些 std_key 的 (本期/上期 - 1)
GROWTH_KEYS: list[str] = [
    "total_operating_revenue",
    "operating_cost",
    "operating_profit",
    "net_profit",
    "net_profit_attributable_to_parent",
    "net_cash_from_operating",
    "accounts_receivable",
    "notes_receivable",
    "receivables_financing",
    "inventories",
    "accounts_payable",
    "notes_payable",
    "contract_liabilities",
    "fixed_assets",
    "construction_in_progress",
    "total_assets",
    "total_liabilities",
    "total_equity",
    "capital_expenditure",
]

UNITS: dict[str, str] = {name: unit for name, unit, _ in METRICS}


def years(parsed: dict) -> list[str]:
    """报表期间的年份，新到旧。"""
    return [p.split("-")[0] for p in parsed["statements"]["income_statement"]["periods"]]


def compute(parsed: dict) -> dict[str, dict[str, float | None]]:
    """→ { metric: { year: value|None } }，另含 growth_<std_key> 与各 std_key 原值。"""
    values, pages = index_parsed(parsed)
    period_years = years(parsed)
    out: dict[str, dict[str, float | None]] = {}

    for name, _unit, formula in METRICS:
        out[name] = {
            year: evaluate(formula, year, values, pages, strict=False) for year in period_years
        }

    for std_key in GROWTH_KEYS:
        series: dict[str, float | None] = {}
        for newer, older in zip(period_years, period_years[1:]):
            current = evaluate(std_key, newer, values, pages, strict=False)
            previous = evaluate(std_key, older, values, pages, strict=False)
            series[newer] = (
                None if current is None or not previous else (current / previous - 1) * 100
            )
        out[f"growth_{std_key}"] = series

    return out


def raw(parsed: dict, std_key: str) -> dict[str, float | None]:
    """按年份取某个 std_key 的原值（资产负债表自动落到年末时点）。"""
    values, pages = index_parsed(parsed)
    return {
        year: evaluate(std_key, year, values, pages, strict=False) for year in years(parsed)
    }
