#!/usr/bin/env python3
"""L6 入口：把 parsed + findings + figures 汇编成 reports/report_<code>.html。

**L4 是硬门禁。** findings 缺失、schema 不合规、parsed_sha256 不符（陈旧分析）、
或任一条证据回指不上 parsed，本脚本一律非零退出且不产出 HTML —— 宁可没有报告，
也不要一份没有经过校验的报告。门禁逻辑复用 scripts/check_findings.py，不另写一套。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import check_findings  # noqa: E402

from my_quant.common import PARSED_DIR  # noqa: E402
from my_quant.report import build  # noqa: E402

ANALYSIS_DIR = ROOT / "analysis"
FIGURES_DIR = ROOT / "figures"
REPORTS_DIR = ROOT / "reports"


def _gate(findings: dict, parsed: dict, parsed_path: Path) -> list[str]:
    """schema + 新鲜度 + 证据回指 + 公式重算，全部由 check_findings 执行。"""
    import jsonschema

    schema = json.loads(check_findings.SCHEMA_PATH.read_text(encoding="utf-8"))
    try:
        jsonschema.validate(findings, schema)
    except jsonschema.ValidationError as exc:
        return [f"findings 不符合 schema：{exc.message}（位置 {list(exc.absolute_path)}）"]
    problems, _filled = check_findings.check(findings, parsed, parsed_path, fill=False)
    return problems


def build_one(code: str, figures_dir: Path, out_path: Path) -> int:
    parsed_path = PARSED_DIR / f"parsed_{code}.json"
    findings_path = ANALYSIS_DIR / f"findings_{code}.json"

    if not parsed_path.exists():
        print(f"缺少 {parsed_path}，先跑 scripts/parse_report.py", file=sys.stderr)
        return 2
    if not findings_path.exists():
        print(
            f"缺少 {findings_path} —— L4 风险研判尚未完成。\n"
            f"这一层必须由 Claude Code 亲自读 {parsed_path.name} 研判并手写 findings，"
            f"代码不会替它生成，流水线在此停下。",
            file=sys.stderr,
        )
        return 2

    parsed = json.loads(parsed_path.read_text(encoding="utf-8"))
    findings = json.loads(findings_path.read_text(encoding="utf-8"))

    problems = _gate(findings, parsed, parsed_path)
    if problems:
        print(f"✗ L4 门禁不通过，{len(problems)} 处对不上，不出报告：", file=sys.stderr)
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1

    try:
        build.write(parsed, findings, figures_dir, out_path)
    except FileNotFoundError as exc:
        print(f"✗ {exc}", file=sys.stderr)
        return 2

    size_kb = out_path.stat().st_size / 1024
    n_evidence = sum(
        len(f["evidence"])
        for group in ("findings", "cross_checks")
        for f in findings[group]
    )
    print(
        f"✓ {out_path.relative_to(ROOT)}（{size_kb:,.0f} KB，图片已内嵌）\n"
        f"  {len(findings['findings'])} 条风险结论 + {len(findings['cross_checks'])} 条勾稽，"
        f"{n_evidence} 条证据全部回指 parsed，{len(findings['unresolved'])} 项留白"
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="汇编单文件 HTML 投研报告")
    parser.add_argument("code", nargs="?", help="股票代码；缺省则汇编 analysis/ 下全部")
    parser.add_argument("--figures-dir", type=Path, help="图表目录，默认 figures/<code>/")
    parser.add_argument("--out", type=Path, help="输出路径，默认 reports/report_<code>.html")
    args = parser.parse_args()

    if args.code:
        codes = [args.code]
    else:
        codes = [p.stem.removeprefix("findings_") for p in sorted(ANALYSIS_DIR.glob("findings_*.json"))]
    if not codes:
        print("analysis/ 下没有 findings 文件，L4 研判尚未完成", file=sys.stderr)
        return 2
    if len(codes) > 1 and (args.out or args.figures_dir):
        parser.error("--out / --figures-dir 只能配合单个 code 使用")

    exit_code = 0
    for code in codes:
        figures_dir = args.figures_dir or FIGURES_DIR / code
        out_path = args.out or REPORTS_DIR / f"report_{code}.html"
        print(f"\n===== 汇编 {code} =====")
        exit_code = max(exit_code, build_one(code, figures_dir, out_path))
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
