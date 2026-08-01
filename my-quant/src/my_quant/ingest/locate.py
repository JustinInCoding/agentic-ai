"""L0 定位层：只定位报表在 PDF 中的位置与元信息，不抽取任何数值。

关键风险：A 股年报把「合并报表」与「母公司报表」紧邻排布，且边界常在页面中间。
因此区间必须带页内 y 坐标，且标题必须匹配带编号的表头（如 "1、合并资产负债表"），
以避免误命中会计政策附注里出现的同名词汇。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

import pdfplumber

# 附注正文里也会出现"合并资产负债表"等字样，所以要求带编号前缀的独立标题行
_TITLE_RE = re.compile(
    r"^(\d+)\s*、\s*(合并|母公司)(资产负债表|利润表|现金流量表)\s*$"
)
# A+H 两地上市的公司同页会出现 H 股代码，必须优先锚定 A 股代码
_STOCK_CODE_RES = (
    re.compile(r"A\s*股股票代码[：:\s]*([0-9]{6})"),
    re.compile(r"(?:股票代码|证券代码)[：:\s]*([0-9]{6})"),
)
_COMPANY_RE = re.compile(r"编制单位[：:]\s*(\S+)")
_YEAR_RE = re.compile(r"(20\d{2})\s*年年度报告")
_UNIT_RE = re.compile(r"单位[：:]\s*(千元|万元|亿元|元)")

_UNIT_SCALE = {"元": 1.0, "千元": 1e3, "万元": 1e4, "亿元": 1e8}

STATEMENT_KEYS = {
    "资产负债表": "balance_sheet",
    "利润表": "income_statement",
    "现金流量表": "cash_flow",
}


@dataclass
class Anchor:
    page_index: int
    top: float
    scope: str  # 合并 | 母公司
    statement: str  # 资产负债表 | 利润表 | 现金流量表
    title_raw: str


@dataclass
class Region:
    """一张报表的物理区间：[(page, y_from, y_to), ...]"""

    statement: str
    key: str
    anchor: Anchor
    spans: list[tuple[int, float, float]] = field(default_factory=list)
    unit_raw: str = "元"

    @property
    def unit_scale(self) -> float:
        return _UNIT_SCALE[self.unit_raw]

    @property
    def page_numbers(self) -> list[int]:
        return [p + 1 for p, _, _ in self.spans]


def find_anchors(pdf: pdfplumber.PDF) -> list[Anchor]:
    anchors: list[Anchor] = []
    for page_index, page in enumerate(pdf.pages):
        for line in page.extract_text_lines() or []:
            match = _TITLE_RE.match(line["text"].strip())
            if match:
                anchors.append(
                    Anchor(
                        page_index=page_index,
                        top=line["top"],
                        scope=match.group(2),
                        statement=match.group(3),
                        title_raw=line["text"].strip(),
                    )
                )
    anchors.sort(key=lambda a: (a.page_index, a.top))
    return anchors


def _region_from_anchors(
    pdf: pdfplumber.PDF, anchor: Anchor, next_anchor: Anchor | None
) -> Region:
    key = STATEMENT_KEYS[anchor.statement]
    region = Region(statement=anchor.statement, key=key, anchor=anchor)

    if next_anchor is None:
        # 末表兜底：只取标题所在页余下部分，避免吞掉后续无关章节
        end_page, end_top = anchor.page_index, float("inf")
    else:
        end_page, end_top = next_anchor.page_index, next_anchor.top

    for page_index in range(anchor.page_index, end_page + 1):
        y_from = anchor.top if page_index == anchor.page_index else 0.0
        y_to = end_top if page_index == end_page else float("inf")
        if y_to - y_from > 1:
            region.spans.append((page_index, y_from, y_to))

    unit_text = pdf.pages[anchor.page_index].extract_text() or ""
    unit_match = _UNIT_RE.search(unit_text[unit_text.find(anchor.title_raw) :])
    if unit_match:
        region.unit_raw = unit_match.group(1)
    return region


def locate_consolidated(pdf: pdfplumber.PDF) -> dict[str, Region]:
    """定位三张合并报表。区间终点为下一个报表标题（通常是对应的母公司报表）。"""
    anchors = find_anchors(pdf)
    regions: dict[str, Region] = {}
    for i, anchor in enumerate(anchors):
        if anchor.scope != "合并":
            continue
        next_anchor = anchors[i + 1] if i + 1 < len(anchors) else None
        key = STATEMENT_KEYS[anchor.statement]
        if key in regions:  # 只取首次出现（正式报表），忽略后续重复
            continue
        regions[key] = _region_from_anchors(pdf, anchor, next_anchor)
    return regions


def extract_meta(pdf: pdfplumber.PDF) -> dict:
    head = "\n".join((page.extract_text() or "") for page in pdf.pages[:15])
    code = next(
        (m.group(1) for r in _STOCK_CODE_RES if (m := r.search(head))), None
    )
    year = _YEAR_RE.search(head)
    company = _COMPANY_RE.search("\n".join((p.extract_text() or "") for p in pdf.pages[:130]))
    return {
        "company": company.group(1) if company else None,
        "code": code,
        "report_year": int(year.group(1)) if year else None,
        "page_count": len(pdf.pages),
    }
