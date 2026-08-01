#!/usr/bin/env python3
"""L1 解析入口：年报 PDF → data/parsed/parsed_<code>.json，并跑会计恒等式自检。

只解析，不分析。恒等式 fail 时以非零码退出，避免坏数据流向下游。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_quant.common import DATA_DIR, PARSED_DIR, ROOT  # noqa: E402
from my_quant.parsing.assemble import parse_pdf  # noqa: E402

SCHEMA_PATH = ROOT / "schemas" / "parsed.schema.json"


def _validate(parsed: dict) -> None:
    import jsonschema

    jsonschema.validate(parsed, json.loads(SCHEMA_PATH.read_text(encoding="utf-8")))


def _report(parsed: dict) -> None:
    meta = parsed["meta"]
    print(f"公司：{meta['company']}（{meta['code']}） {meta['report_year']} 年报")
    print(f"来源：{meta['source_pdf']}  共 {meta['source_page_count']} 页")
    for key, anchor in meta["anchors"].items():
        pages = parsed["statements"][key]["pages"]
        items = parsed["statements"][key]["items"]
        filled = sum(1 for i in items if i["has_value"])
        print(
            f"  {key:<17} p{pages[0]}-{pages[-1]}  标题「{anchor['title_raw']}」 "
            f"单位 {anchor['unit_raw']}  科目 {len(items)} 行（有值 {filled}）"
        )

    print("\n会计恒等式自检：")
    for check in parsed["checks"]:
        mark = {"pass": "✓", "warn": "!", "fail": "✗", "skipped": "-"}[check["status"]]
        detail = check.get("detail", "")
        if check["status"] in {"pass", "warn", "fail"}:
            detail = f"实际 {check['actual']:,.0f} vs 期望 {check['expected']:,.0f} 差 {check['diff']:,.0f}"
        print(f"  {mark} {check['rule']} [{check['period']}] {check['description']}  {detail}")
    print("  小结：" + "  ".join(f"{k}={v}" for k, v in parsed["checks_summary"].items()))

    needs_review = [u for u in parsed["unmapped"] if u["has_value"]]
    if needs_review:
        print(f"\n未映射到 std_key 但有数值的科目（{len(needs_review)} 项，需人工确认）：")
        for entry in needs_review:
            print(f"  - [{entry['statement']}] p{entry['page']} {entry['name_raw']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="解析 A 股年报 PDF 的三张合并报表")
    parser.add_argument("pdf", nargs="?", help="年报 PDF 路径；缺省则解析 data/ 下所有 PDF")
    parser.add_argument("--out-dir", default=str(PARSED_DIR))
    args = parser.parse_args()

    pdfs = [Path(args.pdf)] if args.pdf else sorted(DATA_DIR.glob("*.pdf"))
    if not pdfs:
        print("data/ 下没有 PDF", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    exit_code = 0

    for pdf_path in pdfs:
        print(f"\n===== 解析 {pdf_path.name} =====")
        parsed = parse_pdf(pdf_path)
        _validate(parsed)
        _report(parsed)
        code = parsed["meta"]["code"] or pdf_path.stem
        out_path = out_dir / f"parsed_{code}.json"
        out_path.write_text(
            json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        print(f"\n已落盘：{out_path.relative_to(Path.cwd()) if out_path.is_absolute() else out_path}")
        if parsed["checks_summary"]["fail"]:
            print("恒等式校验存在 fail，请勿直接用于下游分析", file=sys.stderr)
            exit_code = 1

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
