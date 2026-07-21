"""Shared paths, unit normalization, field dictionary."""
from __future__ import annotations

import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR      = ROOT / "data"
PARSED_DIR    = ROOT / "data" / "parsed"
FIGURES_DIR   = ROOT / "figures"
ANALYSIS_DIR  = ROOT / "analysis"
REPORTS_DIR   = ROOT / "reports"
SCHEMAS_DIR   = ROOT / "schemas"
PROMPTS_DIR   = ROOT / "prompts"

SCHEMA_PARSED   = "parsed/1.0"
SCHEMA_FINDINGS = "findings/1.0"

# 单位 → 换算到 CNY 元 的乘子
UNIT_FACTORS: dict[str, float] = {
    "元":     1.0,
    "千元":   1_000.0,
    "万元":   10_000.0,
    "百万元": 1_000_000.0,
    "亿元":   100_000_000.0,
}


# 字段字典（三张表）— 值是"canonical 中文表头别名"列表。
# 匹配规则见 parsing/extract.py::_canonicalize，对每行取 label 分割 [（(：:] 前的核心串做精确匹配。
FIELD_DICT: dict[str, dict[str, list[str]]] = {
    "balance": {
        # 流动资产
        "cash":                       ["货币资金"],
        "trading_fin_assets":          ["交易性金融资产"],
        "notes_receivable":            ["应收票据"],
        "accounts_receivable":         ["应收账款"],
        "receivables_financing":       ["应收款项融资"],
        "prepayments":                 ["预付款项"],
        "other_receivables":           ["其他应收款"],
        "inventory":                   ["存货"],
        "contract_assets":             ["合同资产"],
        "other_current_assets":        ["其他流动资产"],
        "total_current_assets":        ["流动资产合计"],
        # 非流动资产
        "long_term_equity_invest":     ["长期股权投资"],
        "other_equity_invest":         ["其他权益工具投资"],
        "fixed_assets":                ["固定资产"],
        "cip":                         ["在建工程"],
        "right_of_use_assets":         ["使用权资产"],
        "intangible_assets":           ["无形资产"],
        "goodwill":                    ["商誉"],
        "lt_prepaid_expenses":         ["长期待摊费用"],
        "deferred_tax_assets":         ["递延所得税资产"],
        "other_non_current_assets":    ["其他非流动资产"],
        "total_non_current_assets":    ["非流动资产合计"],
        "total_assets":                ["资产总计"],
        # 流动负债
        "short_term_borrow":           ["短期借款"],
        "notes_payable":               ["应付票据"],
        "accounts_payable":            ["应付账款"],
        "contract_liabilities":        ["合同负债"],
        "payroll_payable":             ["应付职工薪酬"],
        "taxes_payable":               ["应交税费"],
        "other_payables":              ["其他应付款"],
        "current_portion_lt_liab":     ["一年内到期的非流动负债"],
        "other_current_liab":          ["其他流动负债"],
        "total_current_liab":          ["流动负债合计"],
        # 非流动负债
        "long_term_borrow":            ["长期借款"],
        "bonds_payable":               ["应付债券"],
        "lease_liabilities":           ["租赁负债"],
        "estimated_liab":              ["预计负债"],
        "deferred_income":             ["递延收益"],
        "deferred_tax_liab":           ["递延所得税负债"],
        "total_non_current_liab":      ["非流动负债合计"],
        "total_liab":                  ["负债合计"],
        # 所有者权益
        "share_capital":               ["股本"],
        "capital_reserve":             ["资本公积"],
        "treasury_stock":              ["减", "库存股"],  # "减：库存股" canonical→"减"，见下方特例
        "other_comprehensive_income":  ["其他综合收益"],
        "special_reserve":             ["专项储备"],
        "surplus_reserve":             ["盈余公积"],
        "retained_earnings":           ["未分配利润"],
        "equity_parent":               ["归属于母公司所有者权益合计"],
        "minority_interest":           ["少数股东权益"],
        "total_equity":                ["所有者权益合计"],
        "total_liab_and_equity":       ["负债和所有者权益总计"],
    },
    "income": {
        "total_revenue":     ["营业总收入"],
        "revenue":           ["其中", "营业收入"],   # "其中：营业收入" — 用后处理去歧义；直接"营业收入"作为一级标题
        "total_op_cost":     ["营业总成本"],
        "operating_cost":    ["营业成本"],
        "tax_surcharges":    ["税金及附加"],
        "sales_expense":     ["销售费用"],
        "admin_expense":     ["管理费用"],
        "rd_expense":        ["研发费用"],
        "financial_expense": ["财务费用"],
        "other_income":      ["其他收益"],
        "invest_income":     ["投资收益"],
        "fair_value_pnl":    ["公允价值变动收益"],
        "credit_impair":     ["信用减值损失"],
        "asset_impair":      ["资产减值损失"],
        "asset_disposal":    ["资产处置收益"],
        "operating_profit":  ["营业利润"],
        "non_op_income":     ["营业外收入"],
        "non_op_expense":    ["营业外支出"],
        "total_profit":      ["利润总额"],
        "income_tax":        ["所得税费用"],
        "net_profit":        ["净利润"],
        "net_profit_attr":   ["归属于母公司股东的净利润"],
        "minority_pnl":      ["少数股东损益"],
        "basic_eps":         ["基本每股收益"],
        "diluted_eps":       ["稀释每股收益"],
    },
    "cashflow": {
        "cash_from_sales":         ["销售商品、提供劳务收到的现金"],
        "tax_refund":              ["收到的税费返还"],
        "cash_in_op_other":        ["收到其他与经营活动有关的现金"],
        "cash_in_op_total":        ["经营活动现金流入小计"],
        "cash_paid_goods":         ["购买商品、接受劳务支付的现金"],
        "cash_paid_employees":     ["支付给职工以及为职工支付的现金"],
        "cash_paid_taxes":         ["支付的各项税费"],
        "cash_out_op_other":       ["支付其他与经营活动有关的现金"],
        "cash_out_op_total":       ["经营活动现金流出小计"],
        "cfo":                     ["经营活动产生的现金流量净额"],
        "cash_in_inv_total":       ["投资活动现金流入小计"],
        "capex":                   ["购建固定资产、无形资产和其他长期资产支付的现金"],
        "cash_paid_invest":        ["投资支付的现金"],
        "cash_out_inv_total":      ["投资活动现金流出小计"],
        "cfi":                     ["投资活动产生的现金流量净额"],
        "cash_from_financing":     ["吸收投资收到的现金"],
        "cash_from_borrow":        ["取得借款收到的现金"],
        "cash_in_fin_total":       ["筹资活动现金流入小计"],
        "cash_repay_debt":         ["偿还债务支付的现金"],
        "cash_paid_dividends":     ["分配股利、利润或偿付利息支付的现金"],
        "cash_out_fin_total":      ["筹资活动现金流出小计"],
        "cff":                     ["筹资活动产生的现金流量净额"],
        "fx_effect":               ["汇率变动对现金及现金等价物的影响"],
        "cash_net_change":         ["现金及现金等价物净增加额"],
        "cash_beg":                ["期初现金及现金等价物余额"],
        "cash_end":                ["期末现金及现金等价物余额"],
    },
}


def normalize_amount(value: float | None, unit: str) -> float | None:
    """把任意单位金额换算成 CNY-元。"""
    if value is None:
        return None
    factor = UNIT_FACTORS.get(unit)
    if factor is None:
        raise ValueError(f"未知单位：{unit!r}")
    return value * factor


def sha256_file(path: Path) -> str:
    """返回文件 sha256 hex。"""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()
