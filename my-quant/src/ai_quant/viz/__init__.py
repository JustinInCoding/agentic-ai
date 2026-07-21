"""L3 Viz: 固定图表出图。

图 id（供 findings.figure_captions 与 report 引用，稳定不改名）：
    fig_revenue_trend          营收/归母净利趋势
    fig_margin_trend           毛利率/净利率/ROE 趋势
    fig_expense_ratio          三费率结构堆叠
    fig_dupont                 杜邦分解
    fig_cash_vs_profit         经营现金流 vs 净利润 + 净现比
    fig_asset_structure        资产结构环形
    fig_liability_structure    负债结构环形
    fig_cashflow_waterfall     现金流量瀑布
"""

from .charts import render_all  # noqa: F401
