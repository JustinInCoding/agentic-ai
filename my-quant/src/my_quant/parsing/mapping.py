"""中文科目名 → std_key 别名词典。

原则：命中不了就留 std_key=None 并进 unmapped[]，绝不猜、绝不静默丢弃。
同一 std_key 在一张表里可能被两行命中（如银行业模板里空着的"利息收入"与
财务费用项下有值的"利息收入"），冲突时保留有数值的那一行。
"""

from __future__ import annotations

import re

from ..common import strip_note

# 层级前缀不参与别名匹配，但保留在 name_raw 里
_PREFIX_RE = re.compile(r"^(其中|加|减|其他)[：:]")

BALANCE_SHEET_ALIASES: dict[str, str] = {
    "货币资金": "cash_and_equivalents",
    "交易性金融资产": "trading_financial_assets",
    "衍生金融资产": "derivative_financial_assets",
    "应收票据": "notes_receivable",
    "应收账款": "accounts_receivable",
    "应收票据及应收账款": "notes_and_accounts_receivable",
    "应收款项融资": "receivables_financing",
    "预付款项": "prepayments",
    "其他应收款": "other_receivables",
    "应收股利": "dividends_receivable",
    "存货": "inventories",
    "合同资产": "contract_assets",
    "一年内到期的非流动资产": "non_current_assets_due_within_one_year",
    "其他流动资产": "other_current_assets",
    "流动资产合计": "total_current_assets",
    "长期应收款": "long_term_receivables",
    "长期股权投资": "long_term_equity_investments",
    "其他权益工具投资": "other_equity_investments",
    "其他非流动金融资产": "other_non_current_financial_assets",
    "投资性房地产": "investment_property",
    "固定资产": "fixed_assets",
    "在建工程": "construction_in_progress",
    "使用权资产": "right_of_use_assets",
    "无形资产": "intangible_assets",
    "开发支出": "development_expenditure",
    "商誉": "goodwill",
    "长期待摊费用": "long_term_prepaid_expenses",
    "递延所得税资产": "deferred_tax_assets",
    "其他非流动资产": "other_non_current_assets",
    "非流动资产合计": "total_non_current_assets",
    "资产总计": "total_assets",
    "短期借款": "short_term_borrowings",
    "交易性金融负债": "trading_financial_liabilities",
    "衍生金融负债": "derivative_financial_liabilities",
    "应付票据": "notes_payable",
    "应付账款": "accounts_payable",
    "应付票据及应付账款": "notes_and_accounts_payable",
    "预收款项": "advances_from_customers",
    "合同负债": "contract_liabilities",
    "应付职工薪酬": "employee_benefits_payable",
    "应交税费": "taxes_payable",
    "其他应付款": "other_payables",
    "应付股利": "dividends_payable",
    "一年内到期的非流动负债": "non_current_liabilities_due_within_one_year",
    "其他流动负债": "other_current_liabilities",
    "流动负债合计": "total_current_liabilities",
    "长期借款": "long_term_borrowings",
    "应付债券": "bonds_payable",
    "租赁负债": "lease_liabilities",
    "长期应付款": "long_term_payables",
    "预计负债": "provisions",
    "递延收益": "deferred_income",
    "递延所得税负债": "deferred_tax_liabilities",
    "其他非流动负债": "other_non_current_liabilities",
    "非流动负债合计": "total_non_current_liabilities",
    "负债合计": "total_liabilities",
    "股本": "share_capital",
    "实收资本": "share_capital",
    "资本公积": "capital_reserve",
    "库存股": "treasury_stock",
    "其他综合收益": "other_comprehensive_income",
    "专项储备": "special_reserve",
    "盈余公积": "surplus_reserve",
    "一般风险准备": "general_risk_reserve",
    "未分配利润": "retained_earnings",
    "归属于母公司所有者权益合计": "equity_attributable_to_parent",
    "少数股东权益": "minority_interests",
    "所有者权益合计": "total_equity",
    "负债和所有者权益总计": "total_liabilities_and_equity",
}

INCOME_STATEMENT_ALIASES: dict[str, str] = {
    "营业总收入": "total_operating_revenue",
    "营业收入": "operating_revenue",
    "营业总成本": "total_operating_cost",
    "营业成本": "operating_cost",
    "税金及附加": "taxes_and_surcharges",
    "销售费用": "selling_expenses",
    "管理费用": "admin_expenses",
    "研发费用": "rd_expenses",
    "财务费用": "finance_expenses",
    "利息费用": "interest_expense",
    "利息收入": "interest_income",
    "其他收益": "other_income",
    "投资收益": "investment_income",
    "对联营企业和合营企业的投资收益": "investment_income_from_associates",
    "以摊余成本计量的金融资产终止确认收益": "gain_on_derecognition_amortized_cost_assets",
    "汇兑收益": "exchange_gains",
    "净敞口套期收益": "net_hedge_exposure_gains",
    "公允价值变动收益": "fair_value_change_income",
    "信用减值损失": "credit_impairment_loss",
    "资产减值损失": "asset_impairment_loss",
    "资产处置收益": "asset_disposal_income",
    "营业利润": "operating_profit",
    "营业外收入": "non_operating_income",
    "营业外支出": "non_operating_expenses",
    "利润总额": "total_profit",
    "所得税费用": "income_tax_expense",
    "净利润": "net_profit",
    "持续经营净利润": "net_profit_continuing_operations",
    "终止经营净利润": "net_profit_discontinued_operations",
    "归属于母公司股东的净利润": "net_profit_attributable_to_parent",
    "归属于母公司所有者的净利润": "net_profit_attributable_to_parent",
    "少数股东损益": "minority_interest_income",
    "其他综合收益的税后净额": "other_comprehensive_income_after_tax",
    "归属母公司所有者的其他综合收益的税后净额": "oci_after_tax_attributable_to_parent",
    "归属于母公司所有者的其他综合收益的税后净额": "oci_after_tax_attributable_to_parent",
    "归属于少数股东的其他综合收益的税后净额": "oci_after_tax_minority",
    "综合收益总额": "total_comprehensive_income",
    "归属于母公司所有者的综合收益总额": "total_comprehensive_income_attributable_to_parent",
    "归属于少数股东的综合收益总额": "total_comprehensive_income_minority",
    "基本每股收益": "basic_eps",
    "稀释每股收益": "diluted_eps",
}

CASH_FLOW_ALIASES: dict[str, str] = {
    "销售商品、提供劳务收到的现金": "cash_from_sales",
    "收到的税费返还": "tax_refunds_received",
    "收到其他与经营活动有关的现金": "other_cash_received_operating",
    "经营活动现金流入小计": "operating_cash_inflow_subtotal",
    "购买商品、接受劳务支付的现金": "cash_paid_for_goods",
    "支付给职工以及为职工支付的现金": "cash_paid_to_employees",
    "支付的各项税费": "taxes_paid",
    "支付其他与经营活动有关的现金": "other_cash_paid_operating",
    "经营活动现金流出小计": "operating_cash_outflow_subtotal",
    "经营活动产生的现金流量净额": "net_cash_from_operating",
    "收回投资收到的现金": "cash_from_investment_recovery",
    "取得投资收益收到的现金": "cash_from_investment_income",
    "处置固定资产、无形资产和其他长期资产收回的现金净额": "cash_from_asset_disposal",
    "处置子公司及其他营业单位收到的现金净额": "cash_from_subsidiary_disposal",
    "收到其他与投资活动有关的现金": "other_cash_received_investing",
    "投资活动现金流入小计": "investing_cash_inflow_subtotal",
    "购建固定资产、无形资产和其他长期资产支付的现金": "capital_expenditure",
    "投资支付的现金": "cash_paid_for_investments",
    "取得子公司及其他营业单位支付的现金净额": "cash_paid_for_subsidiary_acquisition",
    "支付其他与投资活动有关的现金": "other_cash_paid_investing",
    "投资活动现金流出小计": "investing_cash_outflow_subtotal",
    "投资活动产生的现金流量净额": "net_cash_from_investing",
    "吸收投资收到的现金": "cash_from_investors",
    "子公司吸收少数股东投资收到的现金": "cash_from_minority_investors",
    "取得借款收到的现金": "cash_from_borrowings",
    "收到其他与筹资活动有关的现金": "other_cash_received_financing",
    "筹资活动现金流入小计": "financing_cash_inflow_subtotal",
    "偿还债务支付的现金": "debt_repayment",
    "分配股利、利润或偿付利息支付的现金": "dividends_and_interest_paid",
    "子公司支付给少数股东的股利、利润": "dividends_paid_to_minority",
    "支付其他与筹资活动有关的现金": "other_cash_paid_financing",
    "筹资活动现金流出小计": "financing_cash_outflow_subtotal",
    "筹资活动产生的现金流量净额": "net_cash_from_financing",
    "汇率变动对现金及现金等价物的影响": "effect_of_fx_on_cash",
    "现金及现金等价物净增加额": "net_increase_in_cash",
    "期初现金及现金等价物余额": "cash_at_beginning",
    "期末现金及现金等价物余额": "cash_at_end",
}

ALIASES: dict[str, dict[str, str]] = {
    "balance_sheet": BALANCE_SHEET_ALIASES,
    "income_statement": INCOME_STATEMENT_ALIASES,
    "cash_flow": CASH_FLOW_ALIASES,
}

# 每股收益是"元/股"，不随报表金额单位（千元）换算
UNSCALED_KEYS = {"basic_eps", "diluted_eps"}


def lookup(statement_key: str, name_raw: str) -> str | None:
    candidate = strip_note(name_raw)
    table = ALIASES[statement_key]
    if candidate in table:
        return table[candidate]
    stripped = _PREFIX_RE.sub("", candidate)
    return table.get(stripped)
