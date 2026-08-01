"""把抽取到的行装配成 parsed_<code>.json 契约结构。

三条硬约束：
- 数值缺失写 null，不用 0 兜底；
- 未命中别名词典的科目保留在 items 里（std_key=null）并汇总进 unmapped；
- 金额统一换算到「元」，每股收益等非金额科目不换算。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import pdfplumber

from ..common import PARSER_VERSION, normalize_name, parse_number, sha256_file
from ..ingest.locate import Region, extract_meta, locate_consolidated
from . import mapping
from .checks import run_checks, summarize
from .extract import extract_rows, is_header_row, resolve_periods


def _build_statement(
    pdf: pdfplumber.PDF, region: Region, report_year: int | None
) -> tuple[dict, list[dict]]:
    rows, columns, header_labels = extract_rows(pdf, region)
    periods = resolve_periods(header_labels, report_year)
    if not periods:
        raise ValueError(f"{region.statement}: 未能识别期间列表头")

    items: list[dict] = []
    unmapped: list[dict] = []
    assigned: dict[str, int] = {}

    for row in rows:
        if is_header_row(row):
            continue
        name_raw = normalize_name(row.label)
        if not name_raw:
            continue
        raw_values = row.values[: len(periods)]
        std_key = mapping.lookup(region.key, name_raw)
        scale = 1.0 if std_key in mapping.UNSCALED_KEYS else region.unit_scale
        values: dict[str, float | None] = {}
        for period, raw in zip(periods, raw_values):
            number = parse_number(raw)
            values[period] = None if number is None else number * scale
        has_value = any(v is not None for v in values.values())

        if std_key and std_key in assigned:
            previous = items[assigned[std_key]]
            if any(v is not None for v in previous["values"].values()) or not has_value:
                # 同一 std_key 被重复命中（多为通用模板里的空行），保留有数值的那一条
                std_key = None
            else:
                previous["std_key"] = None
                unmapped.append(
                    {
                        "name_raw": previous["name_raw"],
                        "page": previous["page"],
                        "reason": "duplicate_std_key",
                        "has_value": False,
                    }
                )

        item = {
            "std_key": std_key,
            "name_raw": name_raw,
            "values": values,
            "page": row.page_number,
            "has_value": has_value,
        }
        if std_key:
            assigned[std_key] = len(items)
        elif has_value:
            unmapped.append(
                {
                    "name_raw": name_raw,
                    "page": row.page_number,
                    "reason": "no_alias",
                    "has_value": True,
                }
            )
        items.append(item)

    statement = {
        "title_raw": region.anchor.title_raw,
        "pages": region.page_numbers,
        "unit_raw": region.unit_raw,
        "periods": periods,
        "column_labels": header_labels,
        "items": items,
    }
    return statement, unmapped


def parse_pdf(pdf_path: Path) -> dict:
    with pdfplumber.open(pdf_path) as pdf:
        meta = extract_meta(pdf)
        regions = locate_consolidated(pdf)
        missing = {"balance_sheet", "income_statement", "cash_flow"} - regions.keys()
        if missing:
            raise ValueError(f"未定位到合并报表：{sorted(missing)}")

        statements: dict[str, dict] = {}
        unmapped: list[dict] = []
        for key, region in regions.items():
            statement, statement_unmapped = _build_statement(pdf, region, meta["report_year"])
            statements[key] = statement
            unmapped.extend({**u, "statement": key} for u in statement_unmapped)

        unit_scales = {r.unit_scale for r in regions.values()}
        checks = run_checks(statements, min(unit_scales))

    return {
        "meta": {
            "company": meta["company"],
            "code": meta["code"],
            "report_year": meta["report_year"],
            "source_pdf": pdf_path.name,
            "source_sha256": sha256_file(pdf_path),
            "source_page_count": meta["page_count"],
            "unit": "元",
            "parser_version": PARSER_VERSION,
            "extracted_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "anchors": {
                key: {"title_raw": r.anchor.title_raw, "page": r.anchor.page_index + 1, "unit_raw": r.unit_raw}
                for key, r in regions.items()
            },
        },
        "statements": statements,
        "checks": checks,
        "checks_summary": summarize(checks),
        "unmapped": unmapped,
    }
