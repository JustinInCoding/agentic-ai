"""三表抽取器。

策略（文本层年报，无需 OCR）：
    1) 在整份 PDF 里定位"1、合并资产负债表" / "3、合并利润表" / "5、合并现金流量表" 起始锚点
    2) 用下一节的锚点作为该表的终止边界（如"2、母公司资产负债表"）
    3) 每一行 tokenize 后：末尾连续的数字型 token 是值，前面的是标签
    4) 标签规范化 → 精确匹配 FIELD_DICT
    5) 单位（"千元"等）从段首"单位：xxx"抽出，统一乘子到 CNY-元

输出：list[dict]，每年一份 parsed/1.0（列一=当期，列二=对比）。
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pdfplumber

from ..common import (
    FIELD_DICT,
    SCHEMA_PARSED,
    UNIT_FACTORS,
    normalize_amount,
)
from ..ingest import PDFSource

# 三张合并报表在年报会计报表节中的位置锚点
# 支持多种常见编号格式（不同年报排版不同）
_STATEMENT_START_MARKERS: dict[str, list[str]] = {
    "balance": [
        "1、合并资产负债表",
        "一、合并资产负债表",
        "合并资产负债表",
    ],
    "income": [
        "2、合并利润表",      # 比亚迪顺序
        "3、合并利润表",      # 宁德时代顺序
        "二、合并利润表",
        "三、合并利润表",
        "合并利润表",
    ],
    "cashflow": [
        "4、合并现金流量表",  # 比亚迪顺序
        "5、合并现金流量表",  # 宁德时代顺序
        "四、合并现金流量表",
        "五、合并现金流量表",
        "合并现金流量表",
    ],
}

# 结束锚点（下一个表格的标题）
_STATEMENT_END_MARKERS: dict[str, list[str]] = {
    "balance": [
        "2、母公司资产负债表",
        "二、母公司资产负债表",
        "母公司资产负债表",
        "2、合并利润表",
        "二、合并利润表",
    ],
    "income": [
        "4、母公司利润表",
        "三、母公司利润表",
        "母公司利润表",
        "3、合并股东权益变动表",
        "4、合并现金流量表",
        "三、合并股东权益变动表",
        "四、合并现金流量表",
    ],
    "cashflow": [
        "6、母公司现金流量表",
        "五、母公司现金流量表",
        "母公司现金流量表",
        "股东权益变动表",
    ],
}

# 特殊行：canonical label 之外的补充映射（消歧、冲突）
# "其中：营业收入" canonical 后是 "其中"，会与其它 "其中：*" 冲突。
# 解决办法：在 _match_row 里对 income 的 "其中：营业收入" 做整行前缀匹配的特例。
_INCOME_REVENUE_LINE_PREFIX = "其中：营业收入"
_TREASURY_STOCK_LINE_PREFIX = "减：库存股"

_NUM_RE = re.compile(r"^-?[\d,]+(?:\.\d+)?$")


def _extract_all_text(pdf) -> str:
    return "\n".join((p.extract_text() or "") for p in pdf.pages)


def _slice_section(all_text: str, start_markers: list[str], end_markers: list[str]) -> str:
    """尝试多个起始锚点，找到第一个匹配的，然后找第一个结束锚点。"""
    s = -1
    start_marker = None
    for m in start_markers:
        pos = all_text.find(m)
        if pos >= 0:
            s = pos
            start_marker = m
            break
    if s < 0:
        return ""
    # 找第一个结束锚点
    e = -1
    for m in end_markers:
        pos = all_text.find(m, s + len(start_marker))
        if pos >= 0:
            e = pos
            break
    return all_text[s:e] if e > 0 else all_text[s:]


def _detect_unit(section_text: str) -> str:
    """从段首"单位：千元"抓单位；找不到默认 元。"""
    # 尝试多种位置匹配单位
    patterns = [
        r"单位[：:]\s*([\u4e00-\u9fa5]+)",
        r"单位:([\u4e00-\u9fa5]+)",
        r"单位：([\u4e00-\u9fa5]+)",
        r"金额单位：([\u4e00-\u9fa5]+)",
        r"单位\s*([\u4e00-\u9fa5]+)",
    ]
    for pattern in patterns:
        m = re.search(pattern, section_text[:600])
        if m:
            unit = m.group(1).strip()
            return unit if unit in UNIT_FACTORS else "元"
    # 全文搜索
    for pattern in patterns:
        m = re.search(pattern, section_text)
        if m:
            unit = m.group(1).strip()
            return unit if unit in UNIT_FACTORS else "元"
    return "元"


def _canonicalize(label: str) -> str:
    """去掉前置 中文/阿拉伯 编号 和括号/冒号之后的后缀，返回核心串。"""
    s = label.strip()
    s = re.sub(r"^[一二三四五六七八九十]+、", "", s)          # 中文编号 "一、"
    s = re.sub(r"^\d+[\.、]?", "", s)                 # 阿拉伯数字编号 "1." / "1、" / "1 "
    s = s.strip()
    # 切到第一个 中/英 括号或冒号 之前
    s = re.split(r"[（(：:]", s, maxsplit=1)[0].strip()
    return s


def _parse_rows(section_text: str) -> list[tuple[str, list[float]]]:
    """把一节文本切成 (label_full, [values...]) 行。

    label_full 保留原始行前缀（未 canonicalize），供上层针对"其中：营业收入" 等做整行判定。
    支持左右分栏：一行内两个项目会被拆分成两行。
    """
    rows: list[tuple[str, list[float]]] = []
    for raw in section_text.split("\n"):
        line = raw.strip()
        if not line:
            continue
        # 页脚页码
        if line.isdigit():
            continue
        # 常见页眉/尾
        if line.startswith("宁德时代") or line.startswith("编制单位") or line.startswith("单位：") \
           or line.startswith("项目") or line.startswith("法定代表人"):
            continue

        tokens = line.split()

        # 一行可能有多个项目（左右分栏排版），反复提取直到 tokens 为空
        while tokens:
            vals: list[str] = []

            # 从后往前收集数值 token，只要最后一个 token 是数字就继续 pop
            # 最后 vals 里取最后两个，就是本期和上期
            while tokens and _NUM_RE.match(tokens[-1]):
                vals.insert(0, tokens.pop())
            if not vals:
                # 剩下没数字了，停止
                break

            # 只保留最后两个数值，前面多余的（比如行号）留在后面
            if len(vals) > 2:
                vals = vals[-2:]

            # 从 tokens 末尾向前收集标签单词（直到遇到数字），因为标签在数值左边
            label_tokens: list[str] = []
            while tokens and not _NUM_RE.match(tokens[-1]):
                label_tokens.insert(0, tokens.pop())
            if not label_tokens:
                # 没有标签，跳过
                continue

            label_full = " ".join(label_tokens).strip()
            if not label_full:
                continue

            # 现在 tokens 剩下的是左边项目（下一轮循环处理）
            try:
                values = [float(v.replace(",", "")) for v in vals]
            except ValueError:
                continue
            rows.append((label_full, values))
    return rows


def _match_field(section_name: str, label_full: str) -> str | None:
    """根据 label 定位到 FIELD_DICT[section_name] 中的字段键。"""
    fields = FIELD_DICT[section_name]

    # 特例：income 中的 "其中：营业收入" → revenue
    if section_name == "income" and label_full.startswith(_INCOME_REVENUE_LINE_PREFIX):
        return "revenue"
    # 特例：balance 中的 "减：库存股" → treasury_stock
    if section_name == "balance" and label_full.startswith(_TREASURY_STOCK_LINE_PREFIX):
        return "treasury_stock"

    core = _canonicalize(label_full)
    if not core:
        return None
    # 遍历 FIELD_DICT，第一个 alias == core 的字段命中
    for key, aliases in fields.items():
        if core in aliases:
            # revenue/treasury_stock 只在泛化匹配"其中"/"减"时跳过，
            # 但允许精确匹配"营业收入"/"库存股"
            if key == "revenue" and core == "其中":
                continue
            if key == "treasury_stock" and core == "减":
                continue
            return key
    return None


def _parse_section(section_text: str, section_name: str, global_unit: str) -> tuple[dict[str, list[float]], str]:
    """返回 {field_key: [col1, col2]} 与 unit。同 label 若重复出现取第一次。

    如果当前 section 找不到单位，就用全局单位。
    """
    unit = _detect_unit(section_text)
    if unit == "元" and global_unit != "元":
        # 当前 section 没找到单位，用全局
        unit = global_unit
    out: dict[str, list[float]] = {}
    for label_full, values in _parse_rows(section_text):
        key = _match_field(section_name, label_full)
        if key is None or key in out:
            continue
        out[key] = values
    return out, unit


def _pick(values: list[float], idx: int) -> float | None:
    return values[idx] if idx < len(values) else None


def parse_pdf(src: PDFSource, ocr_on_demand: bool = True) -> list[dict[str, Any]]:
    """解析一份年报，返回两份 parsed/1.0（当期 + 对比期）。"""
    with pdfplumber.open(src.path) as pdf:
        all_text = _extract_all_text(pdf)

    per_section_col_a: dict[str, dict[str, float | None]] = {}
    per_section_col_b: dict[str, dict[str, float | None]] = {}
    per_section_unit:  dict[str, str] = {}

    # 先在整个文本里找一次单位，大部分年报单位只在开头写一次
    # 更具体的 pattern 放前面，先匹配长的
    global_unit = "元"
    patterns = [
        r"报表的单位为：([\u4e00-\u9fa5]+)",
        r"财务附注中报表的单位为：([\u4e00-\u9fa5]+)",
        r"单位为：([\u4e00-\u9fa5]+)",
        r"金额单位：([\u4e00-\u9fa5]+)",
        r"单位[：:]\s*([\u4e00-\u9fa5]+)",
        r"单位:([\u4e00-\u9fa5]+)",
        r"单位：([\u4e00-\u9fa5]+)",
        r"单位\s*([\u4e00-\u9fa5]+)",
    ]
    for pattern in patterns:
        # 搜索全文，董事长致辞可能很长，单位说明在比较深的位置
        m = re.search(pattern, all_text)
        if m:
            gu = m.group(1).strip()
            if gu in UNIT_FACTORS:
                global_unit = gu
                break

    for sec in ["balance", "income", "cashflow"]:
        text = _slice_section(all_text, _STATEMENT_START_MARKERS[sec], _STATEMENT_END_MARKERS[sec])
        if not text:
            per_section_col_a[sec] = {}
            per_section_col_b[sec] = {}
            per_section_unit[sec]  = global_unit
            continue
        parsed, unit = _parse_section(text, sec, global_unit)
        col_a: dict[str, float | None] = {}
        col_b: dict[str, float | None] = {}
        for k, vals in parsed.items():
            a = normalize_amount(_pick(vals, 0), unit) if _pick(vals, 0) is not None else None
            b = normalize_amount(_pick(vals, 1), unit) if _pick(vals, 1) is not None else None
            col_a[k] = a
            col_b[k] = b
        per_section_col_a[sec] = col_a
        per_section_col_b[sec] = col_b
        per_section_unit[sec]  = unit

    # 每股收益不能按 元 归一（本身就是"元/股"），把 unit 换算回退掉
    for sec_dict in (per_section_col_a, per_section_col_b):
        inc = sec_dict.get("income", {})
        u = per_section_unit.get("income", "元")
        factor = UNIT_FACTORS.get(u, 1.0)
        for eps_key in ("basic_eps", "diluted_eps"):
            if inc.get(eps_key) is not None:
                inc[eps_key] = inc[eps_key] / factor  # 撤销刚才的乘子

    def _build(year: int, pick: dict[str, dict[str, float | None]]) -> dict[str, Any]:
        return {
            "schema_version": SCHEMA_PARSED,
            "meta": {
                "code": src.code,
                "name": src.name,
                "year": year,
                "currency": "CNY",
                "unit": "元",
                "source_pdf": str(Path(src.path).as_posix()),
                "sha256": src.sha256,
            },
            "financials": {
                "balance":  pick["balance"],
                "income":   pick["income"],
                "cashflow": pick["cashflow"],
            },
            "quality": {
                "coverage": _coverage(pick),
                "tie_out_errors": [],
                "ocr_pages": [],
            },
        }

    current = _build(src.year, per_section_col_a)
    prior   = _build(src.year - 1, per_section_col_b)
    return [current, prior]


def _coverage(pick: dict[str, dict[str, float | None]]) -> float:
    total = sum(len(FIELD_DICT[s]) for s in ("balance", "income", "cashflow"))
    filled = sum(1 for s in ("balance", "income", "cashflow")
                 for v in pick.get(s, {}).values() if v is not None)
    return round(filled / total, 4) if total else 0.0
