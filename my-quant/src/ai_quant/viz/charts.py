"""matplotlib 图表渲染器。所有图输出到 figures/<code>/<fig_id>.png。"""
from __future__ import annotations

import matplotlib
matplotlib.use('Agg')  # 非交互式后端，避免 GUI 问题
import matplotlib.pyplot as plt
from pathlib import Path
from typing import Any, Sequence


FIG_IDS = (
    "fig_revenue_trend",
    "fig_margin_trend",
    "fig_expense_ratio",
    "fig_dupont",
    "fig_cash_vs_profit",
    "fig_asset_structure",
    "fig_liability_structure",
    "fig_cashflow_waterfall",
)


def _setup_chinese_font() -> None:
    """探测系统中文字体并设置 rcParams。"""
    # Try common Chinese font names that matplotlib can find by name
    font_names = [
        "PingFang SC",
        "PingFang SC Regular",
        "Heiti SC",
        "Songti SC",
        "Noto Sans CJK SC",
        "Source Han Sans CN",
        "Microsoft YaHei",
    ]
    import matplotlib.font_manager as fm

    for font_name in font_names:
        try:
            # Check if font exists
            fm.findfont(font_name)
            # If we get here, it exists
            plt.rcParams['font.family'] = ['sans-serif']
            plt.rcParams['font.sans-serif'] = [font_name] + plt.rcParams['font.sans-serif']
            plt.rcParams['axes.unicode_minus'] = False
            return
        except Exception:
            continue

    # Fallback to direct paths if name lookup fails
    font_paths = [
        "/System/Library/Fonts/PingFang.ttc",
        "/Library/Fonts/Noto Sans CJK SC Regular.otf",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
        "C:/Windows/Fonts/msyh.ttc",
    ]
    for font_path in font_paths:
        if Path(font_path).exists():
            plt.rcParams['font.family'] = 'sans-serif'
            plt.rcParams['font.sans-serif'] = [str(font_path)] + plt.rcParams['font.sans-serif']
            plt.rcParams['axes.unicode_minus'] = False
            return

    # 字体没找到也继续，不抛错
    pass

# 模块加载时就设置字体
_setup_chinese_font()


def _plot_revenue_trend(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """营收与净利润趋势图。"""
    years = [p["meta"]["year"] for p in parsed_list]
    revenues = [p["financials"]["income"].get("revenue") or p["financials"]["income"].get("total_revenue") for p in parsed_list]
    net_profits = [p["financials"]["income"].get("net_profit_attr") or p["financials"]["income"].get("net_profit") for p in parsed_list]

    # 过滤 None
    valid_data = [(y, r, n) for y, r, n in zip(years, revenues, net_profits) if r is not None and n is not None]
    if not valid_data:
        return
    years = [d[0] for d in valid_data]
    revenues = [d[1] / 1e8 for d in valid_data]  # 转成亿元
    net_profits = [d[2] / 1e8 for d in valid_data]

    fig, ax1 = plt.subplots(figsize=(8, 5), dpi=100)

    color = "#2c3e50"
    ax1.set_xlabel("年份")
    ax1.set_ylabel("营收 (亿元)", color=color)
    ax1.plot(years, revenues, marker="o", color=color, label="营收")
    ax1.tick_params(axis="y", labelcolor=color)
    ax1.grid(alpha=0.3)

    ax2 = ax1.twinx()
    color = "#e74c3c"
    ax2.set_ylabel("净利润 (亿元)", color=color)
    ax2.plot(years, net_profits, marker="s", color=color, label="净利润")
    ax2.tick_params(axis="y", labelcolor=color)

    # 合并图例
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left")

    plt.title("营收与净利润趋势")
    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def _plot_margin_trend(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """毛利率趋势图。"""
    years = []
    margins = []
    for p in parsed_list:
        inc = p["financials"]["income"]
        rev = inc.get("revenue") or inc.get("total_revenue")
        cost = inc.get("total_op_cost")
        if rev is None or cost is None or rev == 0:
            continue
        gross_margin = (rev - cost) / rev
        years.append(p["meta"]["year"])
        margins.append(gross_margin * 100)

    if len(years) < 1:
        return

    fig, ax = plt.subplots(figsize=(8, 4), dpi=100)
    ax.plot(years, margins, marker="o", color="#27ae60", linewidth=2)

    ax.set_xlabel("年份")
    ax.set_ylabel("毛利率 (%)")
    ax.set_ylim(0, max(margins) + 5)
    ax.grid(alpha=0.3)
    plt.title("毛利率趋势")
    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def _plot_expense_ratio(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """费用率堆叠柱状图。"""
    years = []
    sales_data = []
    admin_data = []
    rd_data = []
    financial_data = []

    for p in parsed_list:
        inc = p["financials"]["income"]
        rev = inc.get("revenue") or inc.get("total_revenue")
        if rev is None or rev == 0:
            continue
        years.append(p["meta"]["year"])
        sales = (inc.get("sales_expense", 0) or 0) / rev * 100
        admin = (inc.get("admin_expense", 0) or 0) / rev * 100
        rd = (inc.get("rd_expense", 0) or 0) / rev * 100
        financial = abs(inc.get("financial_expense", 0) or 0) / rev * 100
        sales_data.append(sales)
        admin_data.append(admin)
        rd_data.append(rd)
        financial_data.append(financial)

    if len(years) < 1:
        return

    fig, ax = plt.subplots(figsize=(8, 5), dpi=100)
    bottom = [0] * len(years)
    colors = ["#3498db", "#95a5a6", "#9b59b6", "#e67e22"]
    labels = ["销售费用", "管理费用", "研发费用", "财务费用"]

    for data, color, label in zip([sales_data, admin_data, rd_data, financial_data], colors, labels):
        if any(data):
            ax.bar(years, data, bottom=bottom, color=color, label=label, alpha=0.8)
            bottom = [b + d for b, d in zip(bottom, data)]

    ax.set_xlabel("年份")
    ax.set_ylabel("费用率（占营收 %）")
    ax.legend(loc="upper right")
    ax.grid(alpha=0.3, axis="y")
    plt.title("各项费用率占比")
    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def _plot_dupont(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """杜邦分析 ROE 分解图（分组柱状图）。"""
    years = []
    roe_list = []
    roa_list = []
    leverage_list = []
    net_margin_list = []
    asset_turnover_list = []

    for p in parsed_list:
        fin = p["financials"]
        inc = fin["income"]
        bal = fin["balance"]
        rev = inc.get("revenue") or inc.get("total_revenue")
        np = inc.get("net_profit_attr") or inc.get("net_profit")
        equity = bal.get("equity_parent") or bal.get("total_equity")
        assets = bal.get("total_assets")
        if any(v is None for v in [rev, np, equity, assets]) or any(v == 0 for v in [rev, equity, assets]):
            continue

        net_margin = (np / rev) * 100
        asset_turnover = rev / assets
        roa = (np / assets) * 100
        leverage = assets / equity
        roe = (np / equity) * 100

        years.append(p["meta"]["year"])
        net_margin_list.append(net_margin)
        asset_turnover_list.append(asset_turnover)
        roe_list.append(roe)

    if len(years) < 1:
        return

    x = range(len(years))
    width = 0.35

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), dpi=100, gridspec_kw={"height_ratios": [2, 1]})

    # ROE 拆解
    rects1 = ax1.bar([i - width/2 for i in x], net_margin_list, width, label="净利率 (%)", color="#2ecc71")
    rects2 = ax1.bar([i + width/2 for i in x], [v * 10 for v in asset_turnover_list], width, label="资产周转率×10", color="#3498db")
    ax1.set_xticks(x, years)
    ax1.set_ylabel("数值")
    ax1.legend()
    ax1.grid(alpha=0.3, axis="y")
    ax1.set_title("杜邦分解：净利率 vs 资产周转率")

    # ROE 趋势
    ax2.plot(years, roe_list, marker="o", color="#e74c3c", linewidth=2)
    ax2.set_xlabel("年份")
    ax2.set_ylabel("ROE (%)")
    ax2.grid(alpha=0.3)
    ax2.set_title("ROE 趋势")

    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def _plot_cash_vs_profit(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """经营现金流 vs 净利润对比图。"""
    years = []
    cfo_list = []
    profit_list = []

    for p in parsed_list:
        fin = p["financials"]
        cfo = fin["cashflow"].get("cfo")
        np = fin["income"].get("net_profit_attr") or fin["income"].get("net_profit")
        if cfo is None or np is None:
            continue
        years.append(p["meta"]["year"])
        cfo_list.append(cfo / 1e8)
        profit_list.append(np / 1e8)

    if len(years) < 1:
        return

    x = range(len(years))
    width = 0.35

    fig, ax = plt.subplots(figsize=(8, 5), dpi=100)
    rects1 = ax.bar([i - width/2 for i in x], cfo_list, width, label="经营现金流", color="#3498db", alpha=0.8)
    rects2 = ax.bar([i + width/2 for i in x], profit_list, width, label="净利润", color="#e74c3c", alpha=0.8)

    ax.set_xlabel("年份")
    ax.set_ylabel("金额 (亿元)")
    ax.set_xticks(x, years)
    ax.legend()
    ax.grid(alpha=0.3, axis="y")
    ax.set_title("经营活动现金流 vs 净利润")
    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def _plot_asset_structure(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """最新年份资产结构图（饼图）。"""
    last = parsed_list[-1]
    bal = last["financials"]["balance"]
    total = bal.get("total_assets")
    if total is None or total == 0:
        return

    labels = ["流动资产", "固定资产", "长期股权投资", "无形资产及其他", "非流动资产其他"]
    current = bal.get("total_current_assets", 0) or 0
    fixed = bal.get("fixed_assets", 0) or 0
    lt_equity = (bal.get("long_term_equity_invest", 0) or 0) + (bal.get("other_equity_invest", 0) or 0)
    intangible = (bal.get("intangible_assets", 0) or 0) + (bal.get("goodwill", 0) or 0)
    other = (bal.get("total_non_current_assets", 0) or 0) - fixed - lt_equity - intangible

    sizes = [current, fixed, lt_equity, intangible, other]
    sizes = [max(0, s) for s in sizes]
    if sum(sizes) == 0:
        return

    colors = ["#3498db", "#2ecc71", "#9b59b6", "#e67e22", "#95a5a6"]
    explode = [0.05, 0, 0, 0, 0]

    fig, ax = plt.subplots(figsize=(7, 7), dpi=100)
    wedges, texts, autotexts = ax.pie(
        sizes, explode=explode, labels=labels, colors=colors, autopct="%1.1f%%",
        shadow=False, startangle=140
    )
    plt.setp(texts, fontsize=11)
    ax.axis("equal")
    plt.title(f"{last['meta']['year']}年 资产结构")
    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def _plot_liability_structure(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """最新年份负债结构图（饼图）。"""
    last = parsed_list[-1]
    bal = last["financials"]["balance"]
    total = bal.get("total_liab")
    if total is None or total == 0:
        return

    current = bal.get("total_current_liab", 0) or 0
    non_current = (bal.get("total_non_current_liab", 0) or 0)

    labels = ["流动负债", "非流动负债"]
    sizes = [current, non_current]
    colors = ["#3498db", "#e74c3c"]
    explode = [0.05, 0]

    fig, ax = plt.subplots(figsize=(7, 7), dpi=100)
    wedges, texts, autotexts = ax.pie(
        sizes, explode=explode, labels=labels, colors=colors, autopct="%1.1f%%",
        shadow=False, startangle=90
    )
    plt.setp(texts, fontsize=11)
    ax.axis("equal")
    plt.title(f"{last['meta']['year']}年 负债结构")
    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def _plot_cashflow_waterfall(parsed_list: list[dict[str, Any]], out_path: Path) -> None:
    """最新年份现金流瀑布图。"""
    last = parsed_list[-1]
    cf = last["financials"]["cashflow"]
    required = ["cfo", "cfi", "cff"]
    if any(cf.get(k) is None for k in required):
        return

    cfo = cf["cfo"] / 1e8
    cfi = cf["cfi"] / 1e8
    cff = cf["cff"] / 1e8
    net_change = cf.get("cash_net_change", cfo + cfi + cff) / 1e8 if "cash_net_change" in cf else cfo + cfi + cff

    items = ["经营活动", "投资活动", "筹资活动", "净增加额"]
    values = [cfo, cfi, cff, net_change]
    colors = []
    for v in values:
        if v >= 0:
            colors.append("#2ecc71" if v == net_change else "#2ecc71")
        else:
            colors.append("#e74c3c" if v == net_change else "#e74c3c")

    fig, ax = plt.subplots(figsize=(8, 5), dpi=100)

    base = 0
    for i, (item, val, color) in enumerate(zip(items, values, colors)):
        if i == len(items) - 1:
            # 净增加额单独显示
            rect = ax.bar(item, val, color=color, width=0.6)
        else:
            rect = ax.bar(item, val, bottom=base if val > 0 else base + val, color=color, width=0.6)
            base += val

    ax.axhline(y=0, color="black", linewidth=0.8)
    ax.set_ylabel("金额 (亿元)")
    plt.title(f"{last['meta']['year']}年 现金流瀑布")
    ax.grid(alpha=0.3, axis="y")
    plt.tight_layout()
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)


def render_all(parsed_multi_year: list[dict[str, Any]], out_dir: Path) -> dict[str, Path]:
    """输入按年份升序的 parsed 列表，返回 {fig_id: 文件路径}。

    缺数据的图跳过并在返回 dict 中省略该 key。
    """
    _setup_chinese_font()
    out_dir.mkdir(parents=True, exist_ok=True)

    # 按年份升序排序
    parsed_list = sorted(parsed_multi_year, key=lambda p: p["meta"]["year"])

    # 绘图函数字典
    plot_funcs = {
        "fig_revenue_trend": _plot_revenue_trend,
        "fig_margin_trend": _plot_margin_trend,
        "fig_expense_ratio": _plot_expense_ratio,
        "fig_dupont": _plot_dupont,
        "fig_cash_vs_profit": _plot_cash_vs_profit,
        "fig_asset_structure": _plot_asset_structure,
        "fig_liability_structure": _plot_liability_structure,
        "fig_cashflow_waterfall": _plot_cashflow_waterfall,
    }

    results: dict[str, Path] = {}
    for fig_id, func in plot_funcs.items():
        out_path = out_dir / f"{fig_id}.png"
        try:
            func(parsed_list, out_path)
            if out_path.exists():
                results[fig_id] = out_path
        except Exception:
            # 任何错误跳过该图
            continue

    return results
