"""L2 校验层：只报告 pass/warn/fail，绝不修改抽取结果。

金额以千元为单位印在年报上，转成元之后合计项与明细项之间可能有舍入噪声，
所以 pass 容差取一个报表单位（1 千元），超出后按相对误差分级为 warn / fail。
"""

from __future__ import annotations

from dataclasses import dataclass

WARN_RELATIVE_TOLERANCE = 1e-4


@dataclass(frozen=True)
class Rule:
    id: str
    statement: str
    description: str
    target: str
    components: tuple[tuple[int, str], ...]


RULES: tuple[Rule, ...] = (
    Rule(
        "BS-01",
        "balance_sheet",
        "资产总计 = 流动资产合计 + 非流动资产合计",
        "total_assets",
        ((1, "total_current_assets"), (1, "total_non_current_assets")),
    ),
    Rule(
        "BS-02",
        "balance_sheet",
        "负债合计 = 流动负债合计 + 非流动负债合计",
        "total_liabilities",
        ((1, "total_current_liabilities"), (1, "total_non_current_liabilities")),
    ),
    Rule(
        "BS-03",
        "balance_sheet",
        "所有者权益合计 = 归属于母公司所有者权益合计 + 少数股东权益",
        "total_equity",
        ((1, "equity_attributable_to_parent"), (1, "minority_interests")),
    ),
    Rule(
        "BS-04",
        "balance_sheet",
        "资产 = 负债 + 所有者权益",
        "total_assets",
        ((1, "total_liabilities"), (1, "total_equity")),
    ),
    Rule(
        "BS-05",
        "balance_sheet",
        "负债和所有者权益总计 = 资产总计",
        "total_liabilities_and_equity",
        ((1, "total_assets"),),
    ),
    Rule(
        "IS-01",
        "income_statement",
        "利润总额 = 营业利润 + 营业外收入 - 营业外支出",
        "total_profit",
        ((1, "operating_profit"), (1, "non_operating_income"), (-1, "non_operating_expenses")),
    ),
    Rule(
        "IS-02",
        "income_statement",
        "净利润 = 利润总额 - 所得税费用",
        "net_profit",
        ((1, "total_profit"), (-1, "income_tax_expense")),
    ),
    Rule(
        "IS-03",
        "income_statement",
        "净利润 = 归属于母公司股东的净利润 + 少数股东损益",
        "net_profit",
        ((1, "net_profit_attributable_to_parent"), (1, "minority_interest_income")),
    ),
    Rule(
        "IS-04",
        "income_statement",
        "综合收益总额 = 净利润 + 其他综合收益的税后净额",
        "total_comprehensive_income",
        ((1, "net_profit"), (1, "other_comprehensive_income_after_tax")),
    ),
    Rule(
        "IS-05",
        "income_statement",
        "综合收益总额 = 归属于母公司 + 归属于少数股东",
        "total_comprehensive_income",
        (
            (1, "total_comprehensive_income_attributable_to_parent"),
            (1, "total_comprehensive_income_minority"),
        ),
    ),
    Rule(
        "IS-06",
        "income_statement",
        "其他综合收益的税后净额 = 归属于母公司 + 归属于少数股东",
        "other_comprehensive_income_after_tax",
        ((1, "oci_after_tax_attributable_to_parent"), (1, "oci_after_tax_minority")),
    ),
    Rule(
        "CF-01",
        "cash_flow",
        "经营活动现金流量净额 = 流入小计 - 流出小计",
        "net_cash_from_operating",
        ((1, "operating_cash_inflow_subtotal"), (-1, "operating_cash_outflow_subtotal")),
    ),
    Rule(
        "CF-02",
        "cash_flow",
        "投资活动现金流量净额 = 流入小计 - 流出小计",
        "net_cash_from_investing",
        ((1, "investing_cash_inflow_subtotal"), (-1, "investing_cash_outflow_subtotal")),
    ),
    Rule(
        "CF-03",
        "cash_flow",
        "筹资活动现金流量净额 = 流入小计 - 流出小计",
        "net_cash_from_financing",
        ((1, "financing_cash_inflow_subtotal"), (-1, "financing_cash_outflow_subtotal")),
    ),
    Rule(
        "CF-04",
        "cash_flow",
        "现金及现金等价物净增加额 = 经营 + 投资 + 筹资净额 + 汇率变动影响",
        "net_increase_in_cash",
        (
            (1, "net_cash_from_operating"),
            (1, "net_cash_from_investing"),
            (1, "net_cash_from_financing"),
            (1, "effect_of_fx_on_cash"),
        ),
    ),
    Rule(
        "CF-05",
        "cash_flow",
        "期末现金及现金等价物余额 = 期初余额 + 净增加额",
        "cash_at_end",
        ((1, "cash_at_beginning"), (1, "net_increase_in_cash")),
    ),
)


def _value_index(statement: dict) -> dict[str, dict[str, float | None]]:
    return {
        item["std_key"]: item["values"]
        for item in statement["items"]
        if item["std_key"]
    }


def run_checks(statements: dict[str, dict], unit_scale: float) -> list[dict]:
    results: list[dict] = []
    for rule in RULES:
        statement = statements.get(rule.statement)
        if statement is None:
            continue
        index = _value_index(statement)
        for period in statement["periods"]:
            target = index.get(rule.target, {}).get(period)
            parts = [(sign, index.get(key, {}).get(period)) for sign, key in rule.components]
            missing = [key for (_, key), (_, v) in zip(rule.components, parts) if v is None]
            if target is None or missing:
                results.append(
                    {
                        "rule": rule.id,
                        "statement": rule.statement,
                        "description": rule.description,
                        "period": period,
                        "status": "skipped",
                        "detail": "缺少科目：" + "、".join(missing or [rule.target]),
                    }
                )
                continue
            expected = sum(sign * value for sign, value in parts)
            diff = target - expected
            tolerance = max(unit_scale, abs(expected) * 1e-9)
            if abs(diff) <= tolerance:
                status = "pass"
            elif abs(diff) <= abs(expected) * WARN_RELATIVE_TOLERANCE:
                status = "warn"
            else:
                status = "fail"
            results.append(
                {
                    "rule": rule.id,
                    "statement": rule.statement,
                    "description": rule.description,
                    "period": period,
                    "status": status,
                    "expected": expected,
                    "actual": target,
                    "diff": diff,
                    "tolerance": tolerance,
                }
            )
    return results


def summarize(checks: list[dict]) -> dict[str, int]:
    summary = {"pass": 0, "warn": 0, "fail": 0, "skipped": 0}
    for check in checks:
        summary[check["status"]] += 1
    return summary
