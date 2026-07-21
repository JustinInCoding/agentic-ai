#!/usr/bin/env python3
"""单步：加载 parsed + findings + figures，输出 reports/report_<code>.html。"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from jsonschema import validate
from ai_quant.report.build import build_report
from ai_quant.viz.charts import FIG_IDS


def main():
    parser = argparse.ArgumentParser(description="构建 HTML 投研报告")
    parser.add_argument("--code", required=True, help="股票代码 6位")
    parser.add_argument("--parsed-dir", default="data/parsed", help="解析后 JSON 目录")
    parser.add_argument("--figures-dir", default="figures", help="图表目录")
    parser.add_argument("--analysis-dir", default="analysis", help="风险研判目录")
    parser.add_argument("--out-dir", default="reports", help="输出 HTML 目录")
    args = parser.parse_args()

    # 1. 加载所有 parsed
    parsed_dir = Path(args.parsed_dir)
    pattern = f"{args.code}_*.json"
    parsed_files = sorted(parsed_dir.glob(pattern))
    if not parsed_files:
        print(f"错误：未找到解析数据 {parsed_dir / pattern}")
        sys.exit(1)

    parsed_list = []
    for f in parsed_files:
        with open(f, "r", encoding="utf-8") as fp:
            data = json.load(fp)
            parsed_list.append(data)

    # 2. 加载 findings
    findings_path = Path(args.analysis_dir) / f"findings_{args.code}.json"
    if not findings_path.exists():
        print(f"错误：未找到风险研判结果 {findings_path}，请先生成 findings（L4）")
        sys.exit(2)

    with open(findings_path, "r", encoding="utf-8") as fp:
        findings = json.load(fp)

    # 3. 收集 figures 路径
    figures_dir = Path(args.figures_dir) / args.code
    figures: dict[str, Path] = {}
    for fig_id in FIG_IDS:
        fig_path = figures_dir / f"{fig_id}.png"
        if fig_path.exists():
            figures[fig_id] = fig_path

    # 4. 构建报告
    out_path = Path(args.out_dir) / f"report_{args.code}.html"
    result_path = build_report(parsed_list, findings, figures, out_path)

    print(f"报告生成完成：{result_path}")
    print(f"找到 {len(figures)} 张图表文件，全部内嵌到 HTML")


if __name__ == "__main__":
    main()
