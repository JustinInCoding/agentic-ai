"""L1 抽取层：把报表区间内的版面还原成 (科目名, 各期数值) 行。

两个几何事实决定了这里的做法：
1. 折行的长科目名（如"投资收益(损失以"-"号填列)"）在版面上占两行文本，
   但只占一个单元格矩形。所以行边界取自最左列的单元格矩形，而不是文本行，
   否则续行会被当成独立科目、数值列错位。
2. 数值列右对齐。列边界由数字词的右边缘聚类得出，不依赖单元格矩形是否齐全
   （部分页面的数值列没有画出矩形）。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import pdfplumber

from ..common import parse_number
from ..ingest.locate import Region

_MIN_ROW_HEIGHT = 8.0
_MAX_ROW_HEIGHT = 60.0
_NUMERIC_WORD_RE = re.compile(r"^[-\u2212\uff0d(]?[\d,]+(?:\.\d+)?\)?$")
_COLUMN_TOLERANCE = 6.0


@dataclass
class RawRow:
    label: str
    values: list[str]
    page_number: int
    top: float


def _in_span(word: dict, y_from: float, y_to: float) -> bool:
    center = (word["top"] + word["bottom"]) / 2
    return y_from <= center <= y_to


def _numeric_columns(pdf: pdfplumber.PDF, region: Region) -> list[tuple[float, float]]:
    """按数字词右边缘聚类推断数值列的 x 区间。"""
    edges: list[dict] = []
    for page_index, y_from, y_to in region.spans:
        for word in pdf.pages[page_index].extract_words():
            if _NUMERIC_WORD_RE.match(word["text"]) and _in_span(word, y_from, y_to):
                edges.append(word)
    if not edges:
        return []

    clusters: list[list[dict]] = []
    for word in sorted(edges, key=lambda w: w["x1"]):
        if clusters and word["x1"] - clusters[-1][-1]["x1"] <= _COLUMN_TOLERANCE:
            clusters[-1].append(word)
        else:
            clusters.append([word])

    columns = [
        (min(w["x0"] for w in c) - 4, max(w["x1"] for w in c) + 4)
        for c in clusters
        if len(c) >= 5
    ]
    return sorted(columns)


def _row_bands(page: pdfplumber.page.Page, y_from: float, y_to: float) -> list[tuple[float, float]]:
    """用最左列的单元格矩形确定行边界；矩形缺失时退化为按文本行切分。"""
    cells = [
        r
        for r in page.rects
        if _MIN_ROW_HEIGHT <= r["height"] <= _MAX_ROW_HEIGHT and r["width"] >= 8
    ]
    cells = [r for r in cells if y_from <= (r["top"] + r["bottom"]) / 2 <= y_to]
    if cells:
        left = min(r["x0"] for r in cells)
        band_by_top: dict[int, tuple[float, float]] = {}
        for rect in cells:
            if abs(rect["x0"] - left) <= 3:
                band_by_top[round(rect["top"])] = (rect["top"], rect["bottom"])
        if band_by_top:
            return sorted(band_by_top.values())

    bands = []
    for line in page.extract_text_lines() or []:
        if y_from <= (line["top"] + line["bottom"]) / 2 <= y_to:
            bands.append((line["top"], line["bottom"]))
    return sorted(bands)


def _header_columns(
    pdf: pdfplumber.PDF, region: Region
) -> tuple[list[tuple[float, float]], list[str]] | None:
    """用表头行（"项目 期末余额 期初余额"）的词组中心推列边界。

    表头词组中心的两两中点恰好落在单元格真实边界上，比数字右边缘聚类更准，
    还能顺带拿到期间标签。
    """
    for page_index, y_from, y_to in region.spans:
        page = pdf.pages[page_index]
        for line in page.extract_text_lines() or []:
            text = line["text"].replace(" ", "")
            if not text.startswith("项目") or not _in_span(line, y_from, y_to):
                continue
            groups: list[list[dict]] = []
            for word in sorted(page.extract_words(), key=lambda w: w["x0"]):
                if not _in_span(word, line["top"], line["bottom"]):
                    continue
                if groups and word["x0"] - groups[-1][-1]["x1"] <= 3:
                    groups[-1].append(word)
                else:
                    groups.append([word])
            if len(groups) < 2:
                continue
            centers = [
                (min(w["x0"] for w in g) + max(w["x1"] for w in g)) / 2 for g in groups
            ]
            bounds = [(centers[i] + centers[i + 1]) / 2 for i in range(len(centers) - 1)]
            columns = [
                (bounds[i], bounds[i + 1] if i + 1 < len(bounds) else page.width)
                for i in range(len(bounds))
            ]
            labels = ["".join(w["text"] for w in g) for g in groups[1:]]
            return columns, labels
    return None


def extract_rows(
    pdf: pdfplumber.PDF, region: Region
) -> tuple[list[RawRow], list[tuple[float, float]], list[str]]:
    header = _header_columns(pdf, region)
    if header:
        columns, header_labels = header
    else:
        columns, header_labels = _numeric_columns(pdf, region), []
    if not columns:
        raise ValueError(f"{region.statement}: 未能识别任何数值列，版面可能不是预期的表格结构")
    label_right = columns[0][0]

    rows: list[RawRow] = []
    for page_index, y_from, y_to in region.spans:
        page = pdf.pages[page_index]
        words = page.extract_words()
        for band_top, band_bottom in _row_bands(page, y_from, y_to):
            in_band = [w for w in words if _in_span(w, band_top, band_bottom)]
            if not in_band:
                continue
            label = "".join(
                w["text"] for w in sorted(in_band, key=lambda w: (w["top"], w["x0"]))
                if (w["x0"] + w["x1"]) / 2 < label_right
            )
            values = [
                "".join(
                    w["text"] for w in sorted(in_band, key=lambda w: w["x0"])
                    if left <= (w["x0"] + w["x1"]) / 2 <= right
                )
                for left, right in columns
            ]
            if not label.strip() and not any(v.strip() for v in values):
                continue
            rows.append(
                RawRow(
                    label=label.strip(),
                    values=values,
                    page_number=page_index + 1,
                    top=band_top,
                )
            )
    return rows, columns, header_labels


def resolve_periods(header_labels: list[str], report_year: int | None) -> list[str]:
    """把表头列标签归一为期间标识。资产负债表用时点，利润表/现金流量表用年度。"""
    periods: list[str] = []
    for index, text in enumerate(header_labels):
        year_match = re.search(r"(20\d{2})\s*年度?", text)
        if year_match:
            periods.append(year_match.group(1))
        elif "期末" in text and report_year:
            periods.append(f"{report_year}-12-31")
        elif "期初" in text and report_year:
            periods.append(f"{report_year - 1}-12-31")
        else:
            periods.append(f"col{index + 1}")
    return periods


def is_header_row(row: RawRow) -> bool:
    return row.label.replace(" ", "") == "项目"


def row_has_values(row: RawRow) -> bool:
    return any(parse_number(v) is not None for v in row.values)
