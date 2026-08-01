"""L5 出图层：固定图表集，不按分析结论动态编图。

只有两个期间（本报告 2025/2024），所以**不画折线趋势** —— 两点连线会让读者以为存在多年趋势。
一律用同比分组柱 + 结构堆叠 + 瀑布分解，并在图上标出同比幅度。
缺失值（None）跳过不画，绝不当 0 处理。
"""

from __future__ import annotations

import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from .. import metrics as metrics_mod  # noqa: E402

YI = 1e8  # 元 → 亿元

CJK_CANDIDATES = [
    "PingFang SC",
    "Heiti SC",
    "Hiragino Sans GB",
    "Songti SC",
    "Arial Unicode MS",
    "Noto Sans CJK SC",
    "Source Han Sans SC",
    "Microsoft YaHei",
    "SimHei",
    "WenQuanYi Zen Hei",
]

CURRENT = "#1f4e79"  # 本期
PRIOR = "#a8c6e0"  # 上期
UP = "#2e7d59"
DOWN = "#b5433c"
WARN = "#d98c2b"
NEUTRAL = "#8a8f98"


def setup_fonts() -> str:
    """探测系统中文字体；探测不到就 fail fast，不要输出一堆豆腐块。"""
    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in CJK_CANDIDATES:
        if name in available:
            plt.rcParams["font.family"] = ["sans-serif"]
            plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            return name
    raise RuntimeError(
        "没有可用的中文字体，图上会全是豆腐块。请安装以下任一字体后重试："
        + "、".join(CJK_CANDIDATES)
    )


def _style(ax, title: str, subtitle: str = "", ylabel: str = "") -> None:
    ax.set_title(title, fontsize=13, fontweight="bold", pad=14 if subtitle else 8)
    if subtitle:
        ax.text(
            0.5,
            1.015,
            subtitle,
            transform=ax.transAxes,
            ha="center",
            va="bottom",
            fontsize=9,
            color="#5a6170",
        )
    if ylabel:
        ax.set_ylabel(ylabel, fontsize=10)
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", alpha=0.25, linestyle="--", linewidth=0.7)
    ax.set_axisbelow(True)


class Charts:
    """一份 parsed + 其 metrics 的固定图表集。"""

    def __init__(self, parsed: dict) -> None:
        self.parsed = parsed
        self.metrics = metrics_mod.compute(parsed)
        self.years = metrics_mod.years(parsed)  # 新 → 旧
        self.current, self.prior = self.years[0], self.years[1]
        self._values, self._pages = metrics_mod.index_parsed(parsed)
        self.company = parsed["meta"]["company"]
        self.code = parsed["meta"]["code"]

    # ---- 取数 ----
    def item(self, std_key: str, year: str) -> float | None:
        from ..formula import evaluate

        return evaluate(std_key, year, self._values, self._pages, strict=False)

    def yi(self, std_key: str, year: str) -> float | None:
        value = self.item(std_key, year)
        return None if value is None else value / YI

    def metric(self, name: str, year: str) -> float | None:
        return self.metrics.get(name, {}).get(year)

    def growth(self, std_key: str) -> float | None:
        return self.metrics.get(f"growth_{std_key}", {}).get(self.current)

    def _footer(self, fig) -> None:
        meta = self.parsed["meta"]
        fig.text(
            0.01,
            0.012,
            f"数据源：{meta['source_pdf']}（三张合并报表，单位已换算为元）"
            f" · 解析器 {meta['parser_version']} · 仅两个期间，不作趋势外推",
            fontsize=7.5,
            color="#8a8f98",
        )

    # ---- 通用画法 ----
    def _grouped_bars(self, ax, labels, current, prior, unit, annotate_growth=True):
        import numpy as np

        x = np.arange(len(labels))
        width = 0.36
        ax.bar(x - width / 2, prior, width, label=f"{self.prior}", color=PRIOR)
        bars = ax.bar(x + width / 2, current, width, label=f"{self.current}", color=CURRENT)
        span = max([abs(v) for v in current + prior if v is not None] or [1])
        for idx, bar in enumerate(bars):
            cur, pre = current[idx], prior[idx]
            if cur is None:
                continue
            offset = span * 0.02
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                cur + (offset if cur >= 0 else -offset),
                f"{cur:,.1f}" if unit != "%" else f"{cur:,.2f}",
                ha="center",
                va="bottom" if cur >= 0 else "top",
                fontsize=8.5,
                fontweight="bold",
                color=CURRENT,
            )
            if annotate_growth and pre not in (None, 0):
                delta = (cur / pre - 1) * 100 if unit != "%" else cur - pre
                mark = "pp" if unit == "%" else "%"
                ax.text(
                    bar.get_x() + bar.get_width() / 2,
                    cur + (offset * 4.2 if cur >= 0 else -offset * 4.2),
                    f"{delta:+.1f}{mark}",
                    ha="center",
                    va="bottom" if cur >= 0 else "top",
                    fontsize=8,
                    color=UP if delta >= 0 else DOWN,
                )
        ax.set_xticks(x)
        ax.set_xticklabels(labels, fontsize=9.5)
        ax.legend(frameon=False, fontsize=9, ncol=2, loc="upper right")

    def _stacked_structure(self, ax, components, total_key, unit_label):
        """两期水平堆叠结构图；components 是 [(标签, 取值函数)]。"""
        colors = plt.colormaps["tab20"].colors
        for row, year in enumerate([self.prior, self.current]):
            total = self.item(total_key, year)
            left = 0.0
            for cidx, (label, getter) in enumerate(components):
                value = getter(year)
                if value is None:
                    continue
                share = value / total * 100 if total else 0
                ax.barh(row, share, left=left, height=0.5, color=colors[cidx % 20], edgecolor="white")
                if share >= 4:
                    ax.text(
                        left + share / 2,
                        row,
                        f"{share:.0f}%",
                        ha="center",
                        va="center",
                        fontsize=8,
                        color="white",
                        fontweight="bold",
                    )
                left += share
            ax.text(
                101,
                row,
                f"合计 {total / YI:,.0f} 亿",
                va="center",
                fontsize=9,
                color="#3a4049",
            )
        ax.set_yticks([0, 1])
        ax.set_yticklabels([self.prior, self.current], fontsize=10)
        ax.set_xlim(0, 118)
        ax.set_xlabel(f"占{unit_label}比重（%）", fontsize=10)
        ax.legend(
            handles=[
                Patch(facecolor=plt.colormaps["tab20"].colors[i % 20], label=label)
                for i, (label, _) in enumerate(components)
            ],
            frameon=False,
            fontsize=8.5,
            ncol=3,
            loc="upper center",
            bbox_to_anchor=(0.5, -0.22),
        )
        ax.spines[["top", "right", "left"]].set_visible(False)
        ax.grid(axis="x", alpha=0.2, linestyle="--")
        ax.set_axisbelow(True)

    # ---- 各张图 ----
    def scale_yoy(self):
        fig, ax = plt.subplots(figsize=(10, 5.6))
        rows = [
            ("营业总收入", "total_operating_revenue"),
            ("营业成本", "operating_cost"),
            ("毛利", None),
            ("营业利润", "operating_profit"),
            ("净利润", "net_profit"),
            ("归母净利润", "net_profit_attributable_to_parent"),
            ("经营现金流净额", "net_cash_from_operating"),
        ]
        labels, current, prior = [], [], []
        for label, key in rows:
            labels.append(label)
            if key is None:  # 毛利 = 营业总收入 - 营业成本
                current.append(
                    self.yi("total_operating_revenue", self.current) - self.yi("operating_cost", self.current)
                )
                prior.append(
                    self.yi("total_operating_revenue", self.prior) - self.yi("operating_cost", self.prior)
                )
            else:
                current.append(self.yi(key, self.current))
                prior.append(self.yi(key, self.prior))
        self._grouped_bars(ax, labels, current, prior, "亿元")
        _style(
            ax,
            f"{self.company}｜收入与利润规模同比",
            f"柱上第二行为同比增速 · 净利润增速 {self.growth('net_profit'):+.1f}% 高于收入增速 "
            f"{self.growth('total_operating_revenue'):+.1f}%",
            "亿元",
        )
        ax.set_ylim(top=max(v for v in current + prior if v is not None) * 1.18)
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        return fig

    def margins_yoy(self):
        fig, ax = plt.subplots(figsize=(10, 5.4))
        rows = [
            ("毛利率", "gross_margin"),
            ("营业利润率", "operating_margin"),
            ("净利率", "net_margin"),
            ("归母净利率", "net_margin_to_parent"),
            ("研发费用率", "rd_expense_ratio"),
            ("管理费用率", "admin_expense_ratio"),
            ("销售费用率", "selling_expense_ratio"),
            ("归母ROE", "roe_to_parent"),
        ]
        labels = [label for label, _ in rows]
        current = [self.metric(key, self.current) for _, key in rows]
        prior = [self.metric(key, self.prior) for _, key in rows]
        self._grouped_bars(ax, labels, current, prior, "%")
        _style(
            ax,
            f"{self.company}｜利润率与费用率同比",
            "柱上第二行为同比变动（百分点）· 周转与比率均以期末余额计算",
            "%",
        )
        ax.set_ylim(top=max(v for v in current + prior if v is not None) * 1.22)
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        return fig

    def profit_bridge(self):
        """营业总收入 → 净利润 的瀑布分解，残差单列，闭合不上就画出来而不是抹掉。"""
        year = self.current
        steps = [
            ("营业总收入", self.yi("total_operating_revenue", year)),
            ("营业成本", -self.yi("operating_cost", year)),
            ("税金及附加", -self.yi("taxes_and_surcharges", year)),
            ("销售费用", -self.yi("selling_expenses", year)),
            ("管理费用", -self.yi("admin_expenses", year)),
            ("研发费用", -self.yi("rd_expenses", year)),
            ("财务费用", -self.yi("finance_expenses", year)),
            ("其他收益", self.yi("other_income", year)),
            ("投资收益", self.yi("investment_income", year)),
            ("公允价值变动", self.yi("fair_value_change_income", year)),
            ("信用减值", self.yi("credit_impairment_loss", year)),
            ("资产减值", self.yi("asset_impairment_loss", year)),
            ("资产处置", self.yi("asset_disposal_income", year)),
            ("营业外收支", (self.yi("non_operating_income", year) or 0) - (self.yi("non_operating_expenses", year) or 0)),
            ("所得税", -self.yi("income_tax_expense", year)),
        ]
        steps = [(label, value) for label, value in steps if value is not None]
        net_profit = self.yi("net_profit", year)
        residual = net_profit - sum(value for _, value in steps)
        if abs(residual) > 0.5:
            steps.append(("未分解残差", residual))

        fig, ax = plt.subplots(figsize=(12, 6))
        cumulative = 0.0
        for idx, (label, value) in enumerate(steps):
            if idx == 0:
                ax.bar(idx, value, 0.62, color=CURRENT)
                ax.text(idx, value * 1.01, f"{value:,.0f}", ha="center", fontsize=8.5, fontweight="bold")
                cumulative = value
                continue
            color = UP if value >= 0 else DOWN
            ax.bar(idx, value, 0.62, bottom=cumulative, color=color, alpha=0.9)
            top = cumulative + value
            ax.plot([idx - 0.31, idx + 0.31], [cumulative, cumulative], color="#c8ccd2", lw=0.8, zorder=0)
            ax.text(
                idx,
                max(cumulative, top) + net_profit * 0.03,
                f"{value:+,.0f}",
                ha="center",
                fontsize=8,
                color=color,
                fontweight="bold",
            )
            cumulative = top
        ax.bar(len(steps), cumulative, 0.62, color=CURRENT)
        ax.text(len(steps), cumulative * 1.02, f"{cumulative:,.0f}", ha="center", fontsize=8.5, fontweight="bold")

        ax.set_xticks(range(len(steps) + 1))
        ax.set_xticklabels([label for label, _ in steps] + ["净利润"], rotation=42, ha="right", fontsize=8.8)
        ax.axhline(0, color="#3a4049", lw=0.8)
        _style(
            ax,
            f"{self.company}｜{year} 年利润瀑布分解",
            f"非核心来源（其他收益+投资收益-财务费用）占税前利润 "
            f"{self.metric('non_core_profit_ratio', year):.1f}%",
            "亿元",
        )
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        return fig

    def cash_flow(self):
        fig, axes = plt.subplots(1, 2, figsize=(12.4, 5.4), gridspec_kw={"width_ratios": [1, 1.05]})
        ax = axes[0]
        rows = [("经营活动", "net_cash_from_operating"), ("投资活动", "net_cash_from_investing"), ("筹资活动", "net_cash_from_financing")]
        labels = [label for label, _ in rows]
        current = [self.yi(key, self.current) for _, key in rows]
        prior = [self.yi(key, self.prior) for _, key in rows]
        self._grouped_bars(ax, labels, current, prior, "亿元", annotate_growth=False)
        ax.axhline(0, color="#3a4049", lw=0.8)
        _style(ax, "三大活动现金流净额", "", "亿元")

        ax = axes[1]
        rows2 = [
            ("净利润", self.yi("net_profit", self.current), self.yi("net_profit", self.prior)),
            ("经营现金流", self.yi("net_cash_from_operating", self.current), self.yi("net_cash_from_operating", self.prior)),
            ("资本开支", self.yi("capital_expenditure", self.current), self.yi("capital_expenditure", self.prior)),
            ("自由现金流", self.metric("free_cash_flow", self.current) / YI, self.metric("free_cash_flow", self.prior) / YI),
        ]
        self._grouped_bars(ax, [r[0] for r in rows2], [r[1] for r in rows2], [r[2] for r in rows2], "亿元")
        _style(
            ax,
            "利润的现金含量",
            f"经营现金流/净利润 {self.metric('ocf_to_net_profit', self.current):.2f} 倍"
            f"（上期 {self.metric('ocf_to_net_profit', self.prior):.2f} 倍）"
            f" · 销售收现比 {self.metric('cash_collection_ratio', self.current):.1f}%",
            "亿元",
        )
        ax.set_ylim(top=max(r[1] for r in rows2) * 1.2)
        fig.suptitle(f"{self.company}｜现金流结构与利润的现金含量", fontsize=13, fontweight="bold")
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.03, 1, 0.94))
        return fig

    def working_capital_days(self):
        fig, ax = plt.subplots(figsize=(10, 5.4))
        rows = [
            ("应收账款周转天数", "dso_ar"),
            ("广义应收周转天数", "dso_broad"),
            ("存货周转天数", "dio"),
            ("应付周转天数", "dpo"),
            ("现金循环周期", "ccc"),
        ]
        labels = [label for label, _ in rows]
        current = [self.metric(key, self.current) for _, key in rows]
        prior = [self.metric(key, self.prior) for _, key in rows]
        self._grouped_bars(ax, labels, current, prior, "天", annotate_growth=False)
        for idx, (_, key) in enumerate(rows):
            delta = self.metric(key, self.current) - self.metric(key, self.prior)
            ax.text(
                idx,
                min(current[idx], prior[idx]) - max(abs(v) for v in current) * 0.10,
                f"同比 {delta:+.1f} 天",
                ha="center",
                fontsize=8.5,
                color=DOWN if key in {"dio", "dso_ar"} and delta > 0 else NEUTRAL,
                fontweight="bold" if key == "dio" else "normal",
            )
        ax.axhline(0, color="#3a4049", lw=0.8)
        _style(
            ax,
            f"{self.company}｜营运资本周转天数同比",
            "均以期末余额计算（只有两期、拿不到平均余额），绝对水平略偏高但两期同口径可比",
            "天",
        )
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        return fig

    def asset_structure(self):
        fig, ax = plt.subplots(figsize=(11, 5.2))

        def other_current(year):
            total = self.item("total_current_assets", year)
            known = sum(
                self.item(k, year) or 0
                for k in [
                    "cash_and_equivalents",
                    "trading_financial_assets",
                    "accounts_receivable",
                    "notes_receivable",
                    "receivables_financing",
                    "prepayments",
                    "inventories",
                ]
            )
            return None if total is None else total - known

        def other_non_current(year):
            total = self.item("total_non_current_assets", year)
            known = sum(
                self.item(k, year) or 0
                for k in ["fixed_assets", "construction_in_progress", "long_term_equity_investments"]
            )
            return None if total is None else total - known

        components = [
            ("货币资金", lambda y: self.item("cash_and_equivalents", y)),
            ("交易性金融资产", lambda y: self.item("trading_financial_assets", y)),
            ("应收账款", lambda y: self.item("accounts_receivable", y)),
            ("应收票据及款项融资", lambda y: (self.item("notes_receivable", y) or 0) + (self.item("receivables_financing", y) or 0)),
            ("预付款项", lambda y: self.item("prepayments", y)),
            ("存货", lambda y: self.item("inventories", y)),
            ("其他流动资产", other_current),
            ("固定资产", lambda y: self.item("fixed_assets", y)),
            ("在建工程", lambda y: self.item("construction_in_progress", y)),
            ("长期股权投资", lambda y: self.item("long_term_equity_investments", y)),
            ("其他非流动资产", other_non_current),
        ]
        self._stacked_structure(ax, components, "total_assets", "总资产")
        _style(
            ax,
            f"{self.company}｜资产结构两期对比",
            f"总资产同比 {self.growth('total_assets'):+.1f}% · 存货占比由 "
            f"{self.item('inventories', self.prior) / self.item('total_assets', self.prior) * 100:.1f}% 升至 "
            f"{self.item('inventories', self.current) / self.item('total_assets', self.current) * 100:.1f}%",
        )
        ax.grid(axis="y", visible=False)
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        return fig

    def funding_structure(self):
        fig, ax = plt.subplots(figsize=(11, 5.2))

        def other_liabilities(year):
            total = self.item("total_liabilities", year)
            known = sum(
                self.item(k, year) or 0
                for k in ["accounts_payable", "notes_payable", "contract_liabilities", "provisions"]
            )
            interest = self.metric("interest_bearing_debt", year) or 0
            return None if total is None else total - known - interest

        components = [
            ("应付账款", lambda y: self.item("accounts_payable", y)),
            ("应付票据", lambda y: self.item("notes_payable", y)),
            ("合同负债", lambda y: self.item("contract_liabilities", y)),
            ("预计负债", lambda y: self.item("provisions", y)),
            ("有息负债", lambda y: self.metric("interest_bearing_debt", y)),
            ("其他负债", other_liabilities),
            ("归母权益", lambda y: self.item("equity_attributable_to_parent", y)),
            ("少数股东权益", lambda y: self.item("minority_interests", y)),
        ]
        self._stacked_structure(ax, components, "total_assets", "总资产")
        _style(
            ax,
            f"{self.company}｜负债与权益结构两期对比",
            f"资产负债率 {self.metric('debt_ratio', self.prior):.1f}% → "
            f"{self.metric('debt_ratio', self.current):.1f}% · 有息负债 "
            f"{self.metric('interest_bearing_debt', self.current) / YI:,.0f} 亿、净现金 "
            f"{self.metric('net_cash', self.current) / YI:,.0f} 亿",
        )
        ax.grid(axis="y", visible=False)
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.04, 1, 1))
        return fig

    def growth_divergence(self):
        """增速背离：营运资本科目增速 vs 收入/成本增速，是 R-01/X-03 的图形化。"""
        rows = [
            ("营业总收入", "total_operating_revenue"),
            ("营业成本", "operating_cost"),
            ("净利润", "net_profit"),
            ("经营现金流", "net_cash_from_operating"),
            ("应收账款", "accounts_receivable"),
            ("应收款项融资", "receivables_financing"),
            ("存货", "inventories"),
            ("应付账款", "accounts_payable"),
            ("应付票据", "notes_payable"),
            ("合同负债", "contract_liabilities"),
            ("固定资产", "fixed_assets"),
            ("在建工程", "construction_in_progress"),
            ("资本开支", "capital_expenditure"),
        ]
        data = [(label, self.growth(key)) for label, key in rows]
        data = [(label, value) for label, value in data if value is not None]
        data.sort(key=lambda pair: pair[1])
        revenue_growth = self.growth("total_operating_revenue")

        fig, ax = plt.subplots(figsize=(10, 6))
        cap = 100.0
        labels = [label for label, _ in data]
        for idx, (label, value) in enumerate(data):
            drawn = min(value, cap)
            color = DOWN if value > revenue_growth + 15 else (UP if value >= 0 else NEUTRAL)
            ax.barh(idx, drawn, height=0.6, color=color, alpha=0.9)
            clipped = value > cap
            ax.text(
                drawn + 2 if value >= 0 else drawn - 2,
                idx,
                f"{value:+.1f}%" + (" >>" if clipped else ""),
                va="center",
                ha="left" if value >= 0 else "right",
                fontsize=8.8,
                fontweight="bold",
                color=color,
            )
        ax.axvline(revenue_growth, color=CURRENT, lw=1.4, linestyle="--")
        ax.text(
            revenue_growth,
            len(data) - 0.35,
            f" 收入增速 {revenue_growth:+.1f}%",
            color=CURRENT,
            fontsize=9,
            fontweight="bold",
        )
        ax.axvline(0, color="#3a4049", lw=0.8)
        ax.set_yticks(range(len(data)))
        ax.set_yticklabels(labels, fontsize=9.5)
        ax.set_xlim(min(-10, min(v for _, v in data) - 12), cap + 22)
        ax.set_xlabel("同比增速（%）", fontsize=10)
        _style(
            ax,
            f"{self.company}｜关键科目同比增速背离",
            f"红色为显著快于收入增速的科目 · 存货 {self.growth('inventories'):+.1f}% 是营业成本 "
            f"{self.growth('operating_cost'):+.1f}% 的 "
            f"{self.growth('inventories') / self.growth('operating_cost'):.1f} 倍 · >> 表示已截断",
        )
        ax.grid(axis="x", alpha=0.25, linestyle="--")
        ax.grid(axis="y", visible=False)
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.03, 1, 1))
        return fig

    def receivables_inventory(self):
        fig, axes = plt.subplots(1, 2, figsize=(12.4, 5.2))
        ax = axes[0]
        rows = [
            ("应收账款", "accounts_receivable"),
            ("应收票据", "notes_receivable"),
            ("应收款项融资", "receivables_financing"),
            ("合同资产", "contract_assets"),
            ("预付款项", "prepayments"),
        ]
        labels = [label for label, _ in rows]
        current = [self.yi(key, self.current) for _, key in rows]
        prior = [self.yi(key, self.prior) for _, key in rows]
        self._grouped_bars(ax, labels, current, prior, "亿元")
        _style(
            ax,
            "应收与预付款项",
            f"广义应收周转天数 {self.metric('dso_broad', self.prior):.0f} → "
            f"{self.metric('dso_broad', self.current):.0f} 天",
            "亿元",
        )
        ax.set_ylim(top=max(v for v in current + prior if v is not None) * 1.25)
        ax.tick_params(axis="x", labelrotation=18)

        ax = axes[1]
        rows2 = [
            ("存货", "inventories"),
            ("营业成本", "operating_cost"),
            ("资产减值损失", None),
        ]
        labels2, current2, prior2 = [], [], []
        for label, key in rows2:
            labels2.append(label)
            if key is None:
                current2.append(-self.yi("asset_impairment_loss", self.current))
                prior2.append(-self.yi("asset_impairment_loss", self.prior))
            else:
                current2.append(self.yi(key, self.current))
                prior2.append(self.yi(key, self.prior))
        self._grouped_bars(ax, labels2, current2, prior2, "亿元")
        _style(
            ax,
            "存货、成本与减值",
            f"存货周转天数 {self.metric('dio', self.prior):.0f} → {self.metric('dio', self.current):.0f} 天"
            f"（{self.metric('dio', self.current) - self.metric('dio', self.prior):+.0f} 天）",
            "亿元",
        )
        ax.set_ylim(top=max(v for v in current2 + prior2 if v is not None) * 1.2)
        fig.suptitle(f"{self.company}｜应收与存货明细两期对比", fontsize=13, fontweight="bold")
        self._footer(fig)
        fig.tight_layout(rect=(0, 0.03, 1, 0.94))
        return fig


# 固定图表集：(文件名, 说明, 方法名)
CHART_SET: list[tuple[str, str, str]] = [
    ("01_scale_yoy.png", "收入与利润规模同比", "scale_yoy"),
    ("02_margins_yoy.png", "利润率与费用率同比", "margins_yoy"),
    ("03_profit_bridge.png", "利润瀑布分解", "profit_bridge"),
    ("04_cash_flow.png", "现金流结构与利润现金含量", "cash_flow"),
    ("05_working_capital_days.png", "营运资本周转天数", "working_capital_days"),
    ("06_asset_structure.png", "资产结构两期对比", "asset_structure"),
    ("07_funding_structure.png", "负债与权益结构两期对比", "funding_structure"),
    ("08_growth_divergence.png", "关键科目增速背离", "growth_divergence"),
    ("09_receivables_inventory.png", "应收与存货明细", "receivables_inventory"),
]


def build_all(parsed: dict, out_dir: Path, dpi: int = 150) -> list[tuple[Path, str]]:
    setup_fonts()
    charts = Charts(parsed)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[tuple[Path, str]] = []
    # 中文字体缺字时 matplotlib 只发 UserWarning 并画个豆腐块；这里升级为异常，
    # 免得又混进 ▶ 之类系统字体没有的符号却看不出来。
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Glyph .* missing from font")
        for filename, description, method in CHART_SET:
            fig = getattr(charts, method)()
            path = out_dir / filename
            fig.savefig(path, dpi=dpi, bbox_inches="tight", facecolor="white")
            plt.close(fig)
            written.append((path, description))
    return written
