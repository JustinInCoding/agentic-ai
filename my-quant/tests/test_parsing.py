"""解析层单测 + 一个跑真实 PDF 的黄金样本用例。"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from my_quant.common import parse_number, strip_note  # noqa: E402
from my_quant.parsing import mapping  # noqa: E402

PDF_PATH = ROOT / "data" / "宁德时代2025年年度报告.pdf"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("333,512,927", 333512927.0),
        ("-7,199,746", -7199746.0),
        ("－7,199,746", -7199746.0),
        ("(1,234)", -1234.0),
        ("（1,234）", -1234.0),
        ("16.14", 16.14),
        ("", None),
        ("—", None),
        ("不适用", None),
        (None, None),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def test_missing_value_is_none_not_zero():
    """缺失必须是 None：一旦被 0 兜底，下游指标层会算出假比率。"""
    assert parse_number("") is None
    assert parse_number("-") is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("二、营业利润（亏损以“－”号填列）", "营业利润"),
        ("（一）基本每股收益", "基本每股收益"),
        ("1.归属于母公司股东的净利润", "归属于母公司股东的净利润"),
        # 中文数字序号必须带分隔符才算序号，下面两个的首字是科目名的一部分
        ("一年内到期的非流动资产", "一年内到期的非流动资产"),
        ("一般风险准备", "一般风险准备"),
    ],
)
def test_strip_note(raw, expected):
    assert strip_note(raw) == expected


def test_lookup_distinguishes_total_revenue_from_revenue():
    assert mapping.lookup("income_statement", "一、营业总收入") == "total_operating_revenue"
    assert mapping.lookup("income_statement", "其中：营业收入") == "operating_revenue"


def test_lookup_returns_none_for_unknown_item():
    assert mapping.lookup("balance_sheet", "某个年报里不存在的科目") is None


@pytest.mark.skipif(not PDF_PATH.exists(), reason="需要 data/ 下的年报 PDF")
def test_golden_consolidated_parse():
    from my_quant.parsing.assemble import parse_pdf

    parsed = parse_pdf(PDF_PATH)

    assert parsed["meta"]["code"] == "300750"
    assert parsed["meta"]["report_year"] == 2025
    assert parsed["checks_summary"]["fail"] == 0

    # 三张表都必须锚定“合并”，否则说明取到了母公司报表
    for anchor in parsed["meta"]["anchors"].values():
        assert "合并" in anchor["title_raw"]

    values = {
        key: {item["std_key"]: item["values"] for item in statement["items"] if item["std_key"]}
        for key, statement in parsed["statements"].items()
    }
    balance_sheet = values["balance_sheet"]
    assert balance_sheet["total_assets"]["2025-12-31"] == 974_827_544_000
    assert (
        balance_sheet["total_assets"]["2025-12-31"]
        == balance_sheet["total_liabilities"]["2025-12-31"]
        + balance_sheet["total_equity"]["2025-12-31"]
    )

    income = values["income_statement"]
    assert income["total_operating_revenue"]["2025"] == 423_701_834_000
    # 母公司利润表的营业收入，不应出现在合并报表里
    assert income["operating_revenue"]["2025"] != 265_326_794_000
    # 每股收益是元/股，不随千元单位换算
    assert income["basic_eps"]["2025"] == 16.14

    assert values["cash_flow"]["net_cash_from_operating"]["2025"] == 133_219_982_000
