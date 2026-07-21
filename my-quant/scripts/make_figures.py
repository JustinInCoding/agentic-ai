#!/usr/bin/env python3
"""单步：从 data/parsed/<code>_*.json 生成 figures/<code>/*.png。"""
from __future__ import annotations

import sys
import argparse
import json
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from ai_quant.viz.charts import render_all


def main():
    parser = argparse.ArgumentParser(description="从解析好的JSON生成趋势图")
    parser.add_argument("--code", required=True, help="股票代码 6位")
    parser.add_argument("--parsed-dir", default="data/parsed", help="解析后JSON目录")
    parser.add_argument("--out-dir", default="figures", help="输出图片目录")
    args = parser.parse_args()

    # 找到所有匹配 code 的 parsed 文件
    parsed_dir = Path(args.parsed_dir)
    pattern = f"{args.code}_*.json"
    parsed_files = sorted(parsed_dir.glob(pattern))

    if not parsed_files:
        print(f"错误：未找到 {parsed_dir / pattern}，请先运行 parse_report.py")
        exit(1)

    # 加载所有年份
    parsed_list = []
    for f in parsed_files:
        with open(f, "r", encoding="utf-8") as fp:
            data = json.load(fp)
            parsed_list.append(data)

    # 输出目录
    out_dir = Path(args.out_dir) / args.code

    # 渲染所有图表
    results = render_all(parsed_list, out_dir)

    print(f"生成完成：共 {len(results)} 张图 -> {out_dir}")
    for fig_id, path in sorted(results.items()):
        print(f"  {fig_id} -> {path}")


if __name__ == "__main__":
    main()
