#!/usr/bin/env python3
"""L5 出图入口：parsed_<code>.json → figures/<code>/*.png，供 L6 汇编 HTML 内嵌。

只出固定图表集，不按分析结论动态编图。指标在内存里由 L3 现算，不写回 parsed
（否则 parsed 哈希变化会让既有 findings 被判为陈旧分析）。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_quant import metrics as metrics_mod  # noqa: E402
from my_quant.common import PARSED_DIR, ROOT  # noqa: E402
from my_quant.viz import charts  # noqa: E402

FIGURES_DIR = ROOT / "figures"


def _print_metrics(parsed: dict) -> None:
    computed = metrics_mod.compute(parsed)
    years = metrics_mod.years(parsed)
    print(f"\nL3 指标（{' / '.join(years)}）：")
    missing = 0
    for name, unit, _ in metrics_mod.METRICS:
        cells = []
        for year in years:
            value = computed[name][year]
            if value is None:
                missing += 1
                cells.append("—")
            elif unit == "元":
                cells.append(f"{value / 1e8:,.2f} 亿")
            else:
                cells.append(f"{value:,.2f} {unit}")
        print(f"  {name:<26}{'  /  '.join(cells)}")
    print(f"  共 {len(metrics_mod.METRICS)} 项指标，缺失 {missing} 格（缺失即留白，不以 0 兜底）")


def main() -> int:
    parser = argparse.ArgumentParser(description="用 parsed 结构化数据出固定图表集")
    parser.add_argument("code", nargs="?", help="股票代码；缺省则给 data/parsed/ 下所有文件出图")
    parser.add_argument("--out-dir", default=str(FIGURES_DIR))
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--show-metrics", action="store_true", help="打印 L3 指标表")
    args = parser.parse_args()

    paths = (
        [PARSED_DIR / f"parsed_{args.code}.json"]
        if args.code
        else sorted(PARSED_DIR.glob("parsed_*.json"))
    )
    if not paths:
        print("data/parsed/ 下没有 parsed 文件，先跑 scripts/parse_report.py", file=sys.stderr)
        return 2

    for path in paths:
        if not path.exists():
            print(f"{path} 不存在，先跑 scripts/parse_report.py", file=sys.stderr)
            return 2
        parsed = json.loads(path.read_text(encoding="utf-8"))
        code = parsed["meta"]["code"]
        print(f"\n===== 出图 {parsed['meta']['company']}（{code}）{parsed['meta']['report_year']} =====")
        print(f"期间：{' / '.join(metrics_mod.years(parsed))}（仅两期，只出同比与结构图，不画趋势折线）")
        if args.show_metrics:
            _print_metrics(parsed)

        out_dir = Path(args.out_dir) / code
        font = charts.setup_fonts()
        written = charts.build_all(parsed, out_dir, dpi=args.dpi)
        print(f"\n中文字体：{font}")
        for figure_path, description in written:
            size_kb = figure_path.stat().st_size / 1024
            rel = figure_path.relative_to(ROOT)
            print(f"  ✓ {rel}  {description}  {size_kb:,.0f} KB")
        print(f"\n共 {len(written)} 张图 → {out_dir.relative_to(ROOT)}/")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
