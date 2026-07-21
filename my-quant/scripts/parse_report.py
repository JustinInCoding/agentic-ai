"""单步：解析一份 PDF 为 data/parsed/<code>_<year>.json（输出当期+对比期各一份）。"""
from __future__ import annotations

import sys
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import argparse

from ai_quant.common import PARSED_DIR
from ai_quant.ingest import probe_pdf
from ai_quant.parsing.extract import parse_pdf
from ai_quant.parsing.checks import run_checks


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--pdf", required=True, help="路径到年报 PDF")
    p.add_argument("--code", help="显式指定证券代码，不自动探测")
    p.add_argument("--ocr", choices=["auto", "off"], default="auto")
    args = p.parse_args()
    src = probe_pdf(Path(args.pdf), code=args.code)
    print(f"探测到：code={src.code} name={src.name} year={src.year} type={src.report_type} text={src.has_text_layer}")

    parsed_list = parse_pdf(src, ocr_on_demand=(args.ocr == "auto"))
    print(f"解析出 {len(parsed_list)} 个年度数据")

    for pj in parsed_list:
        pj_with_checks = run_checks(pj)
        out_path = PARSED_DIR / f"{pj['meta']['code']}_{pj['meta']['year']}.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(pj_with_checks, f, indent=2, ensure_ascii=False)
        cov = pj_with_checks["quality"]["coverage"]
        errs = pj_with_checks["quality"]["tie_out_errors"]
        print(f"→ {out_path.name} coverage={cov:.1%} errors={len(errs)}")
        for e in errs:
            print(f"  错误: {e}")


if __name__ == "__main__":
    main()
