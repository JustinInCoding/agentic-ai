#!/usr/bin/env python3
"""CLI 入口：跑通完整 DAG → 解析 → 出图 → L4 Gate 等待研判 → 生成报告。

用法：
    python scripts/run_pipeline.py --code 300750 --years 2 --ocr auto
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import argparse

from ai_quant.pipeline.run import run_pipeline, EXIT_OK, EXIT_GATE_BLOCKED, EXIT_INPUT_INSUFFICIENT


def cli() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--code", required=True, help="6 位证券代码")
    p.add_argument("--years", "-y", type=int, default=2, help="最少覆盖年数（默认 2，一份年报自带两年数据）")
    p.add_argument("--ocr", choices=["auto", "off", "on"], default="auto", help="OCR 模式")
    args = p.parse_args()
    exit_code, _ = run_pipeline(code=args.code, min_years=args.years, ocr_mode=args.ocr)
    return exit_code


if __name__ == "__main__":
    raise SystemExit(cli())
