"""HTML 报告构建。

约束：
    - 所有 findings.risks[*].evidence_refs 中的 parsed.* 引用必须在 parsed 中存在，否则 raise
    - fig:* 引用缺失只降级为纯文字块，不 raise
    - 输出单文件 HTML（图 base64 内嵌），A4 打印友好
"""
from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any, Sequence
from jsonschema import validate
from jinja2 import Environment, FileSystemLoader


# 加载 schema
def _load_schema(schema_path: Path):
    with open(schema_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _validate_evidence_refs(findings: dict[str, Any], parsed_multi_year: list[dict[str, Any]]) -> None:
    """校验所有 evidence_refs 中指向 parsed 的引用都存在。

    格式："income.revenue(2024)" → 找对应年份 income.revenue
          "fig:fig_revenue_trend" → 只检查在 figures 存在时显示，缺失不报错
    """
    # 按年份建立索引方便查找
    parsed_by_year: dict[int, dict[str, Any]] = {
        p["meta"]["year"]: p["financials"] for p in parsed_multi_year
    }

    # 检查所有风险和优势的证据引用
    items_to_check = []
    if "risks" in findings and findings["risks"]:
        items_to_check.extend(findings["risks"])
    if "strengths" in findings and findings["strengths"]:
        items_to_check.extend(findings["strengths"])

    for item in items_to_check:
        if "evidence_refs" not in item:
            continue
        for ref in item["evidence_refs"]:
            if ref.startswith("fig:"):
                # 图引用不在这里校验，只在嵌入时处理缺失
                continue
            # parsed 引用：格式 "income.revenue(year)" 或 "balance.cash"
            # 解析
            if "(" in ref:
                # 带年份
                field_part, year_part = ref.split("(", 1)
                year = int(year_part.rstrip(")"))
                parts = field_part.split(".")
            else:
                # 不带年份？按惯例应该带，不过允许最外层
                year = None
                parts = ref.split(".")

            if len(parts) != 2:
                raise ValueError(f"无效证据引用格式: {ref}，应为 'income.revenue(2024)'")

            statement, field = parts

            found = False
            if year is not None:
                # 指定年份
                if year in parsed_by_year:
                    fin = parsed_by_year[year]
                    if statement in fin and field in fin[statement] and fin[statement][field] is not None:
                        found = True
            else:
                # 检查所有年份都存在该字段
                for y, fin in parsed_by_year.items():
                    if statement in fin and field in fin[statement] and fin[statement][field] is not None:
                        found = True
                        break

            if not found:
                raise ValueError(f"证据引用 {ref} 在 parsed 数据中找不到有效值")


def _embed_figure_base64(fig_path: Path) -> str:
    """读取图片文件，返回 base64 编码的 data URI。"""
    with open(fig_path, "rb") as f:
        data = f.read()
    b64 = base64.b64encode(data).decode("utf-8")
    return f"data:image/png;base64,{b64}"


def _collect_figures_base64(figures: dict[str, Path]) -> dict[str, str]:
    """收集所有存在的图表，转为 base64 内嵌。缺失的不加入字典。"""
    result: dict[str, str] = {}
    for fig_id, path in figures.items():
        if path.exists():
            result[fig_id] = _embed_figure_base64(path)
    return result


def _extract_summary_table(parsed_multi_year: list[dict[str, Any]]) -> dict[str, Any]:
    """提取关键指标跨年度汇总表格数据。"""
    parsed_list = sorted(parsed_multi_year, key=lambda p: p["meta"]["year"])
    years = [p["meta"]["year"] for p in parsed_list]

    # 关键指标定义
    def get_rev(p):
        rev = p["financials"]["income"].get("revenue") or p["financials"]["income"].get("total_revenue")
        return rev / 1e8 if rev is not None else None

    def get_np(p):
        np = p["financials"]["income"].get("net_profit_attr") or p["financials"]["income"].get("net_profit")
        return np / 1e8 if np is not None else None

    def get_gm(p):
        rev = p["financials"]["income"].get("revenue") or p["financials"]["income"].get("total_revenue")
        cost = p["financials"]["income"].get("total_op_cost")
        if rev is None or cost is None or rev == 0:
            return None
        return ((rev - cost) / rev) * 100

    def get_cfo(p):
        cfo = p["financials"]["cashflow"].get("cfo")
        return cfo / 1e8 if cfo is not None else None

    key_metrics = [
        ("revenue", "营收（亿元）", get_rev),
        ("net_profit_attr", "归母净利润（亿元）", get_np),
        ("gross_margin", "毛利率%", get_gm),
        ("cfo", "经营现金流（亿元）", get_cfo),
        ("total_assets", "总资产（亿元）", lambda p: p["financials"]["balance"]["total_assets"] / 1e8 if "total_assets" in p["financials"]["balance"] else None),
        ("total_equity", "净资产（亿元）", lambda p: p["financials"]["balance"]["total_equity"] / 1e8 if "total_equity" in p["financials"]["balance"] else None),
    ]

    table_data = []
    for name, label, getter in key_metrics:
        row = {
            "label": label,
            "year_values": [getter(p) for p in parsed_list],
        }
        table_data.append(row)

    return {
        "years": years,
        "rows": table_data,
    }


def _extract_full_financial_tables(parsed_multi_year: list[dict[str, Any]], field_dict: dict[str, dict[str, list[str]]]) -> dict[str, Any]:
    """提取三张表全部有数据的字段，带变化趋势。"""
    from ai_quant.common import FIELD_DICT
    parsed_list = sorted(parsed_multi_year, key=lambda p: p["meta"]["year"])
    years = [p["meta"]["year"] for p in parsed_list]

    tables: dict[str, list[dict]] = {
        "balance": [],
        "income": [],
        "cashflow": [],
    }

    table_names = {
        "balance": "资产负债表",
        "income": "利润表",
        "cashflow": "现金流量表",
    }

    # 遍历每张表
    for table_name, fields in FIELD_DICT.items():
        for field_key, aliases in fields.items():
            # 收集两年数据
            values = []
            for p in parsed_list:
                fin = p["financials"][table_name]
                val = fin.get(field_key)
                values.append(val)
            # 只要两年都没有就跳过不展示
            if all(v is None for v in values):
                continue
            # 第一个别名作为展示标签
            label = aliases[0]
            tables[table_name].append({
                "key": field_key,
                "label": label,
                "year_values": values,
            })

    return {
        "table_names": table_names,
        "tables": tables,
        "years": years,
    }


def _has_ocr(parsed_multi_year: list[dict[str, Any]]) -> bool:
    """检查是否有任何页面使用了 OCR。"""
    for p in parsed_multi_year:
        if "quality" in p and "ocr_pages" in p["quality"] and p["quality"]["ocr_pages"]:
            return True
    return False


def _compute_tie_out_checks(parsed: dict[str, Any]) -> list[dict]:
    """计算每一项勾稽关系验证，返回详细结果用于展示。"""
    from ai_quant.parsing.checks import _abs_error, TIE_OUT_TOLERANCE
    b = parsed["financials"].get("balance", {})
    i = parsed["financials"].get("income", {})
    c = parsed["financials"].get("cashflow", {})

    checks = []

    # 1. 会计恒等式：资产总计 = 负债合计 + 所有者权益总计
    ta  = b.get("total_assets")
    tl  = b.get("total_liab")
    eq  = b.get("total_equity")
    if ta is not None and tl is not None and eq is not None:
        got = tl + eq
        err = _abs_error(got, ta)
        checks.append({
            "name": "会计恒等式",
            "formula": "资产总计 = 负债合计 + 所有者权益",
            "left": f"{ta/1e8:.1f} 亿",
            "right": f"{(tl+eq)/1e8:.1f} 亿",
            "error_pct": err * 100,
            "passed": err <= TIE_OUT_TOLERANCE,
        })
    elif ta is not None:
        checks.append({
            "name": "会计恒等式",
            "formula": "资产总计 = 负债合计 + 所有者权益",
            "error_pct": None,
            "passed": None,
            "note": "缺少负债或所有者权益数据",
        })

    # 2. 资产结构闭合：流动资产 + 非流动资产 ≈ 资产总计
    ca = b.get("total_current_assets")
    nca = b.get("total_non_current_assets")
    ta = b.get("total_assets")
    if ca is not None and nca is not None and ta is not None:
        got = ca + nca
        err = _abs_error(got, ta)
        checks.append({
            "name": "资产结构闭合",
            "formula": "流动资产 + 非流动资产 ≈ 资产总计",
            "left": f"{ta/1e8:.1f} 亿",
            "right": f"{(ca+nca)/1e8:.1f} 亿",
            "error_pct": err * 100,
            "passed": err <= TIE_OUT_TOLERANCE,
        })
    elif ta is not None:
        checks.append({
            "name": "资产结构闭合",
            "formula": "流动资产 + 非流动资产 ≈ 资产总计",
            "error_pct": None,
            "passed": None,
            "note": "缺少流动资产或非流动资产数据",
        })

    # 3. 负债结构闭合：流动负债 + 非流动负债 ≈ 负债总计
    cl = b.get("total_current_liab")
    ncl = b.get("total_non_current_liab")
    tl = b.get("total_liab")
    if cl is not None and ncl is not None and tl is not None:
        got = cl + ncl
        err = _abs_error(got, tl)
        checks.append({
            "name": "负债结构闭合",
            "formula": "流动负债 + 非流动负债 ≈ 负债总计",
            "left": f"{tl/1e8:.1f} 亿",
            "right": f"{(cl+ncl)/1e8:.1f} 亿",
            "error_pct": err * 100,
            "passed": err <= TIE_OUT_TOLERANCE,
        })
    elif tl is not None:
        checks.append({
            "name": "负债结构闭合",
            "formula": "流动负债 + 非流动负债 ≈ 负债总计",
            "error_pct": None,
            "passed": None,
            "note": "缺少流动负债或非流动负债数据",
        })

    # 4. 现金流量表闭合：期初 + 净增加 + 汇率 ≈ 期末
    beg = c.get("cash_beg")
    chg = c.get("cash_net_change")
    end = c.get("cash_end")
    if beg is not None and chg is not None and end is not None:
        fx = c.get("fx_effect", 0.0) or 0.0
        got = beg + chg + fx
        err = _abs_error(got, end)
        # 允许双倍容忍度
        passed = err <= TIE_OUT_TOLERANCE * 2
        checks.append({
            "name": "现金流量表闭合",
            "formula": "期初现金 + 净增加 + 汇率 ≈ 期末现金",
            "left": f"{end/1e8:.1f} 亿",
            "right": f"{(beg+chg+fx)/1e8:.1f} 亿",
            "error_pct": err * 100,
            "passed": passed,
        })
    elif end is not None:
        checks.append({
            "name": "现金流量表闭合",
            "formula": "期初现金 + 净增加 + 汇率 ≈ 期末现金",
            "error_pct": None,
            "passed": None,
            "note": "缺少期初或净增加数据",
        })

    # 5. 营收合理性
    rev = i.get("revenue")
    if rev is not None:
        checks.append({
            "name": "营收合理性",
            "formula": "营业收入 ≥ 0",
            "left": f"{rev/1e8:.1f} 亿",
            "right": "",
            "error_pct": None,
            "passed": rev >= 0,
        })
    else:
        checks.append({
            "name": "营收合理性",
            "formula": "营业收入 ≥ 0",
            "error_pct": None,
            "passed": None,
            "note": "无营业收入数据",
        })

    return checks


def build_report(
    parsed_multi_year: list[dict[str, Any]],
    findings: dict[str, Any],
    figures: dict[str, Path],
    out_path: Path,
) -> Path:
    """渲染 reports/report_<code>.html。

    Returns:
        输出文件路径
    """
    # 1. 校验 findings schema
    schema_path = Path(__file__).resolve().parents[3] / "schemas" / "findings.schema.json"
    findings_schema = _load_schema(schema_path)
    validate(instance=findings, schema=findings_schema)

    # 2. 校验证据引用
    _validate_evidence_refs(findings, parsed_multi_year)

    # 3. 内嵌图表 base64
    embedded_figures = _collect_figures_base64(figures)

    # 4. 准备模板上下文
    # 取最新年份的 meta
    latest = sorted(parsed_multi_year, key=lambda p: p["meta"]["year"])[-1]
    meta = latest["meta"]

    # 提取关键指标汇总表
    summary_table = _extract_summary_table(parsed_multi_year)

    # 提取三张表全部有数据的字段
    from ai_quant.common import FIELD_DICT
    full_financial_tables = _extract_full_financial_tables(parsed_multi_year, FIELD_DICT)

    # 预计算每一年勾稽关系验证详细结果
    tie_out_checks_by_year = []
    for parsed in parsed_multi_year:
        checks = _compute_tie_out_checks(parsed)
        tie_out_checks_by_year.append({
            "year": parsed["meta"]["year"],
            "checks": checks,
            "all_passed": all(c["passed"] is True for c in checks if c["passed"] is not None),
        })

    # OCR 信息
    has_ocr = _has_ocr(parsed_multi_year)

    # 模板环境
    template_dir = Path(__file__).parent / "templates"
    env = Environment(loader=FileSystemLoader(template_dir), autoescape=True)
    template = env.get_template("report.html.j2")

    # 渲染
    html = template.render(
        meta=meta,
        findings=findings,
        summary_table=summary_table,
        full_financial_tables=full_financial_tables,
        tie_out_checks_by_year=tie_out_checks_by_year,
        embedded_figures=embedded_figures,
        has_ocr=has_ocr,
        parsed_list=parsed_multi_year,
    )

    # 写入
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)

    return out_path