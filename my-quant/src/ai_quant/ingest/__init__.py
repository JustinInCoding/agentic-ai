"""L1 Ingest: 发现 data/*.pdf 与元信息。

轻量实现：可从文件名（或首页 PDF 文本）识别公司名/年份/证券代码。
对未知公司回退到 name→code 硬编码表；不认识就要求 CLI 传 --code。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from ..common import sha256_file

# 公司简称 → 6 位证券代码（按需扩充）
NAME_TO_CODE: dict[str, str] = {
    "宁德时代": "300750",
    "比亚迪":   "002594",
}


@dataclass
class PDFSource:
    path: Path
    code: str
    name: str
    year: int            # 报告年度
    report_type: str     # annual / semi / q1 / q3
    sha256: str
    pages: int
    has_text_layer: bool


def _detect_from_filename(name: str) -> tuple[str | None, int | None, str]:
    """从文件名粗抽公司简称 / 年份 / 报告类型。"""
    year = None
    m = re.search(r"(19|20)\d{2}", name)
    if m:
        year = int(m.group())
    company = None
    for cn in NAME_TO_CODE:
        if cn in name:
            company = cn
            break
    if "半年" in name:
        rtype = "semi"
    elif "一季" in name or "Q1" in name:
        rtype = "q1"
    elif "三季" in name or "Q3" in name:
        rtype = "q3"
    else:
        rtype = "annual"
    return company, year, rtype


def probe_pdf(path: Path, code: str | None = None) -> PDFSource:
    """探测一份 PDF，返回 PDFSource。code 可显式传入以覆盖自动识别。"""
    import pdfplumber

    name_guess, year_guess, rtype = _detect_from_filename(path.name)
    with pdfplumber.open(path) as pdf:
        pages = len(pdf.pages)
        # 用前 3 页看是否有文本层，以及尝试从文本里补齐 code / name / year
        head_text = "\n".join((pdf.pages[i].extract_text() or "") for i in range(min(3, pages)))
        has_text_layer = len(head_text.strip()) > 50

    if code is None:
        code = NAME_TO_CODE.get(name_guess or "", "")
        if not code:
            m = re.search(r"(?:股票|证券)代码[：: ]*([036]\d{5})", head_text)
            if m:
                code = m.group(1)
    if not code:
        raise ValueError(f"无法识别证券代码，请通过 --code 显式指定：{path.name}")

    name = name_guess or ""
    if not name:
        m = re.search(r"([\u4e00-\u9fa5]{2,8}(?:股份|集团|科技|有限公司))", head_text)
        if m:
            name = m.group(1)

    year = year_guess or 0
    if not year:
        raise ValueError(f"无法从文件名识别年份：{path.name}")

    return PDFSource(
        path=path,
        code=code,
        name=name,
        year=year,
        report_type=rtype,
        sha256=sha256_file(path),
        pages=pages,
        has_text_layer=has_text_layer,
    )
