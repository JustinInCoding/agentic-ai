"""L6 汇编层：parsed + findings + figures → 单文件 HTML。

**只排版，不产生任何判断。** 页面上每一句结论文本都逐字来自 `findings_<code>.json`，
每一个数字都来自 parsed 原值或 `metrics.compute` 的确定性重算；本模块不写评价、
不挑选结论、不按结论动态编图（图表按 `viz.charts.CHART_SET` 固定顺序全量嵌入）。

图片一律 base64 内嵌，产出是自包含的单个 .html，便于归档与转发。
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .. import metrics
from ..viz.charts import CHART_SET

TEMPLATE_DIR = Path(__file__).parent / "templates"

# severity → (中文名, CSS class)；critical 目前用不到也必须留，schema 允许该取值
SEVERITY_LABELS: dict[str, tuple[str, str]] = {
    "critical": ("严重", "sev-critical"),
    "high": ("高", "sev-high"),
    "medium": ("中", "sev-medium"),
    "low": ("低", "sev-low"),
    "info": ("提示", "sev-info"),
}

CONFIDENCE_LABELS: dict[str, str] = {"high": "高", "medium": "中", "low": "低"}

STATEMENT_LABELS: dict[str, str] = {
    "balance_sheet": "合并资产负债表",
    "income_statement": "合并利润表",
    "cash_flow": "合并现金流量表",
}

METRIC_LABELS: dict[str, str] = {
    "gross_margin": "毛利率",
    "operating_margin": "营业利润率",
    "net_margin": "净利率",
    "net_margin_to_parent": "归母净利率",
    "total_cost_ratio": "营业总成本率",
    "selling_expense_ratio": "销售费用率",
    "admin_expense_ratio": "管理费用率",
    "rd_expense_ratio": "研发费用率",
    "roe_to_parent": "归母净资产收益率",
    "roa": "总资产收益率",
    "effective_tax_rate": "实际税率",
    "non_core_profit_ratio": "非核心利润占税前利润",
    "minority_income_ratio": "少数股东损益占净利润",
    "dso_ar": "应收账款周转天数",
    "dso_broad": "广义应收周转天数",
    "dio": "存货周转天数",
    "dpo": "应付周转天数",
    "ccc": "现金循环周期",
    "debt_ratio": "资产负债率",
    "current_ratio": "流动比率",
    "quick_ratio": "速动比率",
    "interest_bearing_debt": "有息负债",
    "net_cash": "净现金",
    "minority_equity_ratio": "少数股东权益占比",
    "ocf_to_net_profit": "经营现金流／净利润",
    "ocf_to_revenue": "经营现金流／营业收入",
    "cash_collection_ratio": "销售收现比",
    "cash_payment_ratio": "采购付现比",
    "free_cash_flow": "自由现金流",
    "capex_to_revenue": "资本开支／营业收入",
    "restricted_cash_gap": "受限资金差额",
    "restricted_cash_ratio": "受限资金占比",
    "asset_turnover": "总资产周转率",
    "fixed_asset_turnover": "固定资产周转率",
    "provisions_to_revenue": "预计负债／营业收入",
}

# 分组顺序即报告里指标表的呈现顺序，与 metrics.METRICS 的分段注释一致
METRIC_GROUPS: list[tuple[str, list[str]]] = [
    (
        "盈利能力",
        [
            "gross_margin",
            "operating_margin",
            "net_margin",
            "net_margin_to_parent",
            "total_cost_ratio",
            "selling_expense_ratio",
            "admin_expense_ratio",
            "rd_expense_ratio",
            "roe_to_parent",
            "roa",
            "effective_tax_rate",
            "non_core_profit_ratio",
            "minority_income_ratio",
        ],
    ),
    ("营运资本", ["dso_ar", "dso_broad", "dio", "dpo", "ccc"]),
    (
        "杠杆与流动性",
        [
            "debt_ratio",
            "current_ratio",
            "quick_ratio",
            "interest_bearing_debt",
            "net_cash",
            "minority_equity_ratio",
        ],
    ),
    (
        "现金流质量",
        [
            "ocf_to_net_profit",
            "ocf_to_revenue",
            "cash_collection_ratio",
            "cash_payment_ratio",
            "free_cash_flow",
            "capex_to_revenue",
            "restricted_cash_gap",
            "restricted_cash_ratio",
        ],
    ),
    ("资产效率", ["asset_turnover", "fixed_asset_turnover", "provisions_to_revenue"]),
]

GROWTH_LABELS: dict[str, str] = {
    "total_operating_revenue": "营业总收入",
    "operating_cost": "营业成本",
    "operating_profit": "营业利润",
    "net_profit": "净利润",
    "net_profit_attributable_to_parent": "归母净利润",
    "net_cash_from_operating": "经营活动现金流净额",
    "accounts_receivable": "应收账款",
    "notes_receivable": "应收票据",
    "receivables_financing": "应收款项融资",
    "inventories": "存货",
    "accounts_payable": "应付账款",
    "notes_payable": "应付票据",
    "contract_liabilities": "合同负债",
    "fixed_assets": "固定资产",
    "construction_in_progress": "在建工程",
    "total_assets": "资产总计",
    "total_liabilities": "负债合计",
    "total_equity": "所有者权益合计",
    "capital_expenditure": "资本开支",
}


def _assert_labels_complete() -> None:
    """新增指标却忘了配中文名时，在 import 期就炸出来，而不是在报告里露出英文 key。"""
    declared = {name for name, _unit, _f in metrics.METRICS}
    if declared != set(METRIC_LABELS):
        raise RuntimeError(
            f"METRIC_LABELS 与 metrics.METRICS 不同步："
            f"缺 {sorted(declared - set(METRIC_LABELS))}，多 {sorted(set(METRIC_LABELS) - declared)}"
        )
    grouped = [name for _group, names in METRIC_GROUPS for name in names]
    if sorted(grouped) != sorted(declared):
        raise RuntimeError(f"METRIC_GROUPS 未覆盖全部指标：{sorted(declared - set(grouped))}")
    if len(grouped) != len(set(grouped)):
        raise RuntimeError("METRIC_GROUPS 有指标被分到了两个组")
    if set(metrics.GROWTH_KEYS) != set(GROWTH_LABELS):
        raise RuntimeError(
            f"GROWTH_LABELS 与 metrics.GROWTH_KEYS 不同步："
            f"缺 {sorted(set(metrics.GROWTH_KEYS) - set(GROWTH_LABELS))}"
        )


_assert_labels_complete()


def fmt_money(value: float | None) -> str:
    """元 → 亿元。缺失显示破折号，绝不显示 0。"""
    if value is None:
        return "—"
    return f"{value / 1e8:,.2f} 亿元"


def fmt_yuan(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.0f}"


def fmt_value(value: float | None, unit: str) -> str:
    if value is None:
        return "—"
    if unit == "元":
        return fmt_money(value)
    if unit == "%":
        return f"{value:,.2f}%"
    return f"{value:,.2f} {unit}"


def fmt_delta(value: float | None, unit: str) -> str:
    if value is None:
        return "—"
    if unit == "元":
        return f"{value / 1e8:+,.2f} 亿元"
    if unit == "%":
        return f"{value:+,.2f} pp"
    return f"{value:+,.2f} {unit}"


def fmt_pct(value: float | None) -> str:
    if value is None:
        return "—"
    return f"{value:+,.2f}%"


def _sign_class(value: float | None) -> str:
    if value is None:
        return "num-na"
    return "num-up" if value > 0 else "num-down" if value < 0 else ""


def collect_figures(figures_dir: Path) -> list[dict]:
    """按 CHART_SET 固定顺序读图并 base64 内嵌；缺图即报错，不出一份少图的报告。"""
    figures = []
    for filename, description, _method in CHART_SET:
        path = figures_dir / filename
        if not path.exists():
            raise FileNotFoundError(f"缺少图表 {path}，先跑 scripts/make_figures.py")
        figures.append(
            {
                "slug": Path(filename).stem,
                "title": description,
                "data_uri": "data:image/png;base64,"
                + base64.b64encode(path.read_bytes()).decode("ascii"),
            }
        )
    return figures


def _name_lookup(parsed: dict) -> dict[tuple[str, str], str]:
    """(statement, std_key) → 报表原文科目名，让证据表读起来是中文而不是 std_key。"""
    return {
        (statement, item["std_key"]): item["name_raw"]
        for statement, payload in parsed["statements"].items()
        for item in payload["items"]
    }


def _decorate_findings(group: list[dict], parsed: dict) -> list[dict]:
    names = _name_lookup(parsed)
    out = []
    for finding in group:
        evidence = []
        for item in finding["evidence"]:
            if item["kind"] == "item":
                evidence.append(
                    {
                        "kind": "item",
                        "label": names.get(
                            (item["statement"], item["std_key"]), item["std_key"]
                        ),
                        "detail": f"{STATEMENT_LABELS[item['statement']]} · {item['std_key']}",
                        "period": item["period"],
                        "shown": fmt_value(item["value"], item["unit"]),
                        "exact": f"{item['value']:,.0f} 元",
                        "page": item["page"],
                    }
                )
            else:
                evidence.append(
                    {
                        "kind": "derived",
                        "label": item["metric"],
                        "detail": item["formula"],
                        "period": item["period"],
                        "shown": fmt_value(item["value"], item["unit"]),
                        "exact": "由 parsed 重算校验一致",
                        "page": None,
                    }
                )
        severity_label, severity_class = SEVERITY_LABELS[finding["severity"]]
        out.append(
            {
                **finding,
                # counterpoint / related 是 schema 可选字段，模板用 StrictUndefined，这里补齐
                "counterpoint": finding.get("counterpoint"),
                "related": finding.get("related", []),
                "evidence": evidence,
                "severity_label": severity_label,
                "severity_class": severity_class,
                "confidence_label": CONFIDENCE_LABELS.get(
                    finding["confidence"], finding["confidence"]
                ),
                "n_item": sum(1 for e in evidence if e["kind"] == "item"),
                "n_derived": sum(1 for e in evidence if e["kind"] == "derived"),
            }
        )
    return out


def _metric_rows(computed: dict, years: list[str]) -> list[dict]:
    latest, previous = years[0], years[1] if len(years) > 1 else None
    groups = []
    for group_name, names in METRIC_GROUPS:
        rows = []
        for name in names:
            unit = metrics.UNITS[name]
            current = computed[name].get(latest)
            prior = computed[name].get(previous) if previous else None
            delta = None if current is None or prior is None else current - prior
            rows.append(
                {
                    "label": METRIC_LABELS[name],
                    "key": name,
                    "unit": unit,
                    "current": fmt_value(current, unit),
                    "previous": fmt_value(prior, unit),
                    "delta": fmt_delta(delta, unit),
                    "delta_class": _sign_class(delta),
                }
            )
        groups.append({"name": group_name, "rows": rows})
    return groups


def _growth_rows(parsed: dict, computed: dict, years: list[str]) -> list[dict]:
    latest = years[0]
    rows = []
    for std_key in metrics.GROWTH_KEYS:
        series = metrics.raw(parsed, std_key)
        growth = computed[f"growth_{std_key}"].get(latest)
        rows.append(
            {
                "label": GROWTH_LABELS[std_key],
                "key": std_key,
                "current": fmt_money(series.get(latest)),
                "previous": fmt_money(series.get(years[1])) if len(years) > 1 else "—",
                "growth": fmt_pct(growth),
                "growth_class": _sign_class(growth),
            }
        )
    return rows


def _statement_tables(parsed: dict) -> list[dict]:
    tables = []
    for statement in ("balance_sheet", "income_statement", "cash_flow"):
        payload = parsed["statements"][statement]
        anchor = parsed["meta"]["anchors"][statement]
        tables.append(
            {
                "key": statement,
                "label": STATEMENT_LABELS[statement],
                "title_raw": anchor["title_raw"],
                "page": anchor["page"],
                "unit_raw": anchor["unit_raw"],
                "periods": payload["periods"],
                "rows": [
                    {
                        "name_raw": item["name_raw"],
                        # 通用报表模板里的分节行（如「流动资产：」）没有 std_key，是 null
                        "std_key": item["std_key"] or "—",
                        "page": item["page"],
                        # 键名不能叫 values：Jinja 属性查找会先命中 dict.values 方法
                        "cells": [
                            fmt_yuan(item["values"].get(period)) for period in payload["periods"]
                        ],
                    }
                    for item in payload["items"]
                ],
            }
        )
    return tables


def build_html(parsed: dict, findings: dict, figures_dir: Path) -> str:
    computed = metrics.compute(parsed)
    years = metrics.years(parsed)
    env = Environment(
        loader=FileSystemLoader(TEMPLATE_DIR),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    template = env.get_template("report.html.j2")

    risks = _decorate_findings(findings["findings"], parsed)
    crosses = _decorate_findings(findings["cross_checks"], parsed)
    severity_counts = [
        (SEVERITY_LABELS[level][0], SEVERITY_LABELS[level][1], n)
        for level in ("critical", "high", "medium", "low", "info")
        if (n := sum(1 for r in risks if r["severity"] == level))
    ]

    return template.render(
        parsed_meta=parsed["meta"],
        findings_meta=findings["meta"],
        checks=parsed["checks"],
        checks_summary=parsed["checks_summary"],
        unmapped=parsed["unmapped"],
        statement_labels=STATEMENT_LABELS,
        anchors=parsed["meta"]["anchors"],
        risks=risks,
        crosses=crosses,
        severity_counts=severity_counts,
        conclusion=findings["conclusion"],
        unresolved=findings["unresolved"],
        figures=collect_figures(figures_dir),
        metric_groups=_metric_rows(computed, years),
        growth_rows=_growth_rows(parsed, computed, years),
        statements=_statement_tables(parsed),
        years=years,
        n_evidence=sum(len(f["evidence"]) for f in risks + crosses),
        generated_at=datetime.now(timezone.utc)
        .astimezone()
        .strftime("%Y-%m-%d %H:%M:%S %z"),
    )


def write(parsed: dict, findings: dict, figures_dir: Path, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(build_html(parsed, findings, figures_dir), encoding="utf-8")
    return out_path
