#!/usr/bin/env python3
"""L4 门禁：校验 analysis/findings_<code>.json 是否真的挂在 parsed 数据上。

三件事：
  1. schema 合规 + parsed_sha256 与当前 parsed 文件一致（防陈旧分析）；
  2. item 证据必须能在 parsed 里按 std_key + period 命中，value/page 必须相符；
  3. derived 证据的 formula 必须能由 parsed 重算出 value（防手算笔误）。

--fill 用 parsed 的真值回填 item 证据的 value/page（占位 0 时用）。

求值器复用 my_quant.formula（L3 指标层同一套），门禁一律 strict=True：
遇缺失/除零即抛错，让证据造假暴露出来，而不是静默算成 None。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from my_quant.common import PARSED_DIR, ROOT  # noqa: E402
from my_quant.formula import FormulaError, evaluate, index_parsed  # noqa: E402

ANALYSIS_DIR = ROOT / "analysis"
SCHEMA_PATH = ROOT / "schemas" / "findings.schema.json"

# 元：报表原值本身是整数元，只容忍浮点噪声；比率类按四舍五入到 2 位反推容差
TOLERANCE = {"元": 1.0, "%": 0.005, "天": 0.005, "倍": 0.005}

FindingsError = FormulaError
_index_parsed = index_parsed


def _eval_formula(formula: str, period: str, values: dict, pages: dict) -> float:
    return evaluate(formula, period, values, pages, strict=True)


def check(findings: dict, parsed: dict, parsed_path: Path, fill: bool) -> tuple[list[str], int]:
    problems: list[str] = []
    filled = 0
    values, pages = _index_parsed(parsed)

    actual_sha = hashlib.sha256(parsed_path.read_bytes()).hexdigest()
    if findings["meta"]["parsed_sha256"] != actual_sha:
        problems.append(
            f"parsed_sha256 不符：findings 声明 {findings['meta']['parsed_sha256'][:12]}…，"
            f"当前 parsed 是 {actual_sha[:12]}… → 分析已陈旧，需重新研判"
        )
    if findings["meta"]["code"] != parsed["meta"]["code"]:
        problems.append(f"code 不符：{findings['meta']['code']} vs {parsed['meta']['code']}")

    for group in ("findings", "cross_checks"):
        for finding in findings[group]:
            fid = finding["id"]
            for idx, evidence in enumerate(finding["evidence"], 1):
                where = f"{fid} 证据#{idx}"
                if evidence["kind"] == "item":
                    key = (evidence["statement"], evidence["std_key"], evidence["period"])
                    if key not in values:
                        problems.append(f"{where}：parsed 里命中不到 {key}")
                        continue
                    truth = values[key]
                    if truth is None:
                        problems.append(f"{where}：{key} 在 parsed 里为空值")
                        continue
                    page = pages[(evidence["statement"], evidence["std_key"])]
                    if fill and (evidence["value"] == 0 or evidence["page"] == 0):
                        evidence["value"], evidence["page"] = truth, page
                        filled += 1
                        continue
                    if abs(evidence["value"] - truth) > 1.0:
                        problems.append(
                            f"{where}：{evidence['std_key']}@{evidence['period']} "
                            f"写的是 {evidence['value']:,.0f}，parsed 是 {truth:,.0f}"
                        )
                    if evidence["page"] != page:
                        problems.append(
                            f"{where}：{evidence['std_key']} 页码写的是 p{evidence['page']}，"
                            f"parsed 是 p{page}"
                        )
                else:
                    try:
                        recomputed = _eval_formula(
                            evidence["formula"], evidence["period"], values, pages
                        )
                    except FindingsError as exc:
                        problems.append(f"{where}（{evidence['metric']}）：{exc}")
                        continue
                    tol = TOLERANCE[evidence["unit"]]
                    if abs(recomputed - evidence["value"]) > tol:
                        problems.append(
                            f"{where}（{evidence['metric']}@{evidence['period']}）："
                            f"写的是 {evidence['value']:,.4f}，重算是 {recomputed:,.4f}"
                        )

    return problems, filled


def main() -> int:
    parser = argparse.ArgumentParser(description="校验 findings 是否挂在 parsed 的真值上")
    parser.add_argument("code", nargs="?", help="股票代码；缺省则校验 analysis/ 下全部")
    parser.add_argument("--fill", action="store_true", help="用 parsed 真值回填 item 证据的占位 value/page")
    args = parser.parse_args()

    paths = (
        [ANALYSIS_DIR / f"findings_{args.code}.json"]
        if args.code
        else sorted(ANALYSIS_DIR.glob("findings_*.json"))
    )
    if not paths:
        print("analysis/ 下没有 findings 文件，L4 分析尚未完成", file=sys.stderr)
        return 2

    import jsonschema

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    exit_code = 0

    for path in paths:
        if not path.exists():
            print(f"{path} 不存在", file=sys.stderr)
            return 2
        findings = json.loads(path.read_text(encoding="utf-8"))
        code = findings["meta"]["code"]
        parsed_path = PARSED_DIR / f"parsed_{code}.json"
        print(f"\n===== 校验 {path.name} =====")
        if not parsed_path.exists():
            print(f"缺少 {parsed_path}，先跑 scripts/parse_report.py", file=sys.stderr)
            exit_code = 2
            continue

        jsonschema.validate(findings, schema)
        parsed = json.loads(parsed_path.read_text(encoding="utf-8"))
        problems, filled = check(findings, parsed, parsed_path, args.fill)

        if filled:
            path.write_text(
                json.dumps(findings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
            print(f"已回填 {filled} 条 item 证据的 value/page")
            problems, _ = check(findings, parsed, parsed_path, fill=False)

        n_item = sum(
            1
            for group in ("findings", "cross_checks")
            for f in findings[group]
            for e in f["evidence"]
            if e["kind"] == "item"
        )
        n_derived = sum(
            1
            for group in ("findings", "cross_checks")
            for f in findings[group]
            for e in f["evidence"]
            if e["kind"] == "derived"
        )
        print(
            f"结论 {len(findings['findings'])} 条 + 勾稽 {len(findings['cross_checks'])} 条，"
            f"证据 {n_item} 条 item / {n_derived} 条 derived，留白 {len(findings['unresolved'])} 项"
        )

        if problems:
            print(f"\n✗ {len(problems)} 处对不上：")
            for problem in problems:
                print(f"  - {problem}")
            exit_code = 1
        else:
            print("✓ 全部证据可在 parsed 中复现，derived 公式重算一致")

    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
