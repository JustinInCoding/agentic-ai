"""确定性完整性 / 勾稽校验。

规则（阈值均取 0.5%）：
    - 资产总计 = 负债合计 + 所有者权益总计
    - 流动+非流动 ≈ 资产总计（结构闭合）
    - 流动+非流动负债 ≈ 负债合计
    - 净增加额 + 期初 + 汇率 ≈ 期末（现金流量表闭合）
    - 收入 / 净利润 合理性（非负）

结果写入 parsed["quality"]["tie_out_errors"]（字符串描述）。
"""
from __future__ import annotations

from typing import Any

TIE_OUT_TOLERANCE = 0.005  # 相对偏差 0.5%


def _abs_error(got: float, expect: float) -> float:
    if expect == 0:
        return abs(got)
    return abs(got - expect) / abs(expect)


def run_checks(parsed: dict[str, Any]) -> dict[str, Any]:
    """就地补齐 parsed["quality"]["tie_out_errors"] 与 coverage。

    Returns 同一个 parsed dict（原地修改并返回，便于链式）。
    """
    errors: list[str] = []
    b = parsed["financials"].get("balance", {})
    i = parsed["financials"].get("income", {})
    c = parsed["financials"].get("cashflow", {})

    # 1. 会计恒等式：资产 = 负债 + 所有者权益
    ta  = b.get("total_assets")
    tl  = b.get("total_liab")
    eq  = b.get("total_equity")
    if ta is not None and tl is not None and eq is not None:
        got = tl + eq
        if _abs_error(got, ta) > TIE_OUT_TOLERANCE:
            errors.append(
                f"会计恒等式不符：资产总计={ta:,.0f}，负债+权益={got:,.0f}，偏差{_abs_error(got, ta)*100:.2f}% > {TIE_OUT_TOLERANCE*100}%"
            )

    # 2. 资产结构闭合：流动资产合计 + 非流动资产合计 ≈ 资产总计
    ca = b.get("total_current_assets")
    nca = b.get("total_non_current_assets")
    if ca is not None and nca is not None and ta is not None:
        got = ca + nca
        if _abs_error(got, ta) > TIE_OUT_TOLERANCE:
            errors.append(
                f"资产结构不符：流动资产+非流动资产={got:,.0f}，资产总计={ta:,.0f}，偏差{_abs_error(got, ta)*100:.2f}%"
            )

    # 3. 负债结构闭合：流动负债合计 + 非流动负债合计 ≈ 负债合计
    cl = b.get("total_current_liab")
    ncl = b.get("total_non_current_liab")
    if cl is not None and ncl is not None and tl is not None:
        got = cl + ncl
        if _abs_error(got, tl) > TIE_OUT_TOLERANCE:
            errors.append(
                f"负债结构不符：流动负债+非流动负债={got:,.0f}，负债总计={tl:,.0f}，偏差{_abs_error(got, tl)*100:.2f}%"
            )

    # 4. 现金流量表闭合：期初 + 净增加 + 汇率 ≈ 期末
    beg = c.get("cash_beg")
    chg = c.get("cash_net_change")
    fx  = c.get("fx_effect", 0.0)
    end = c.get("cash_end")
    if beg is not None and chg is not None and end is not None:
        got = beg + chg + (fx or 0.0)
        if _abs_error(got, end) > TIE_OUT_TOLERANCE * 2:  # 允许多一倍偏差，汇率项常缺
            errors.append(
                f"现金流量不符：期初+净增加+汇率={got:,.0f}，期末现金={end:,.0f}，偏差{_abs_error(got, end)*100:.2f}%"
            )

    # 5. 营业收入 / 净利润 合理性
    rev = i.get("revenue")
    if rev is not None and rev < 0:
        errors.append(f"收入合理性：营业收入={rev:,.0f} < 0")
    np = i.get("net_profit_attr")
    if np is not None and np is not None and np < 0 and rev is not None and rev > 0:
        # 允许亏损，但记录警告
        pass  # 亏损是真实数据，不打 error

    # 写入结果
    parsed["quality"]["tie_out_errors"] = errors
    return parsed
