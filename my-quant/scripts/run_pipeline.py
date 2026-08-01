#!/usr/bin/env python3
"""一键入口：年报 PDF → 解析 → 出图 → L4 门禁 → 单文件 HTML 报告。

编排 L0–L6 全链路，各层实现一律复用既有模块，本脚本只负责顺序、跳过策略与门禁停机。

两处刻意的设计：

1. **PDF 未变则不重新解析。** `parse_pdf` 每次都会写入新的 `extracted_at`，parsed 文件哈希
   随之改变，会把已经写好的 `findings_<code>.json` 判成陈旧分析。所以只要
   `meta.source_sha256` 与 PDF 一致、`parser_version` 未变，就直接复用既有 parsed；
   确实要重解析用 `--reparse`（届时 findings 变陈旧是正确行为，需要重新研判）。

2. **L4 研判不由代码完成，流水线在此停机。** 没有 findings 或门禁不通过时，本脚本
   打印待研判提示并以非零码退出，不会生成一份没有分析的报告。Claude Code 读 parsed
   写完 findings 后重跑本脚本，即可继续到 L6。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import build_report  # noqa: E402
import parse_report  # noqa: E402

from my_quant.common import DATA_DIR, PARSED_DIR, PARSER_VERSION, sha256_file  # noqa: E402
from my_quant.parsing.assemble import parse_pdf  # noqa: E402
from my_quant.viz import charts  # noqa: E402

ANALYSIS_DIR = ROOT / "analysis"
FIGURES_DIR = ROOT / "figures"
REPORTS_DIR = ROOT / "reports"
SCHEMA_PATH = ROOT / "schemas" / "findings.schema.json"

# build_report.build_one 的退出码语义：2 = findings 缺失，1 = 门禁有对不上的地方
RC_MISSING_FINDINGS = 2
RC_GATE_FAILED = 1


def _resolve_pdf(target: str | None) -> Path:
    """接受 PDF 路径、文件名、或股票代码；歧义一律报错，不猜。"""
    if target is None:
        pdfs = sorted(DATA_DIR.glob("*.pdf"))
        if len(pdfs) != 1:
            raise SystemExit(
                f"data/ 下有 {len(pdfs)} 份 PDF，请显式指定一份：{[p.name for p in pdfs]}"
            )
        return pdfs[0]

    candidate = Path(target)
    if candidate.is_file():
        return candidate
    for path in (DATA_DIR / target, DATA_DIR / f"{target}.pdf"):
        if path.is_file():
            return path
    # 股票代码：既有 parsed 记着自己是从哪份 PDF 来的，续跑时可直接用代码指回原文件
    parsed_path = PARSED_DIR / f"parsed_{target}.json"
    if parsed_path.is_file():
        source = DATA_DIR / json.loads(parsed_path.read_text(encoding="utf-8"))["meta"]["source_pdf"]
        if source.is_file():
            return source
    matches = [p for p in sorted(DATA_DIR.glob("*.pdf")) if target in p.name]
    if len(matches) == 1:
        return matches[0]
    if matches:
        raise SystemExit(f"「{target}」匹配到多份 PDF：{[p.name for p in matches]}")
    raise SystemExit(f"找不到年报 PDF：{target}（data/ 下有 {[p.name for p in DATA_DIR.glob('*.pdf')]}）")


def _reusable_parsed(pdf_sha: str) -> Path | None:
    """找一份 source_sha256 与本 PDF 一致、parser 版本未变的既有 parsed。"""
    for path in sorted(PARSED_DIR.glob("parsed_*.json")):
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))["meta"]
        except (json.JSONDecodeError, KeyError):
            continue
        if meta.get("source_sha256") == pdf_sha and meta.get("parser_version") == PARSER_VERSION:
            return path
    return None


def stage_parse(pdf_path: Path, reparse: bool) -> tuple[str, Path]:
    """L0+L1+L2：定位 → 抽表 → 恒等式自检 → parsed_<code>.json。返回 (code, path)。"""
    print(f"\n=== [1/3] L1+L2 解析 {pdf_path.name} ===")
    pdf_sha = sha256_file(pdf_path)

    if not reparse:
        existing = _reusable_parsed(pdf_sha)
        if existing is not None:
            parsed = json.loads(existing.read_text(encoding="utf-8"))
            code = parsed["meta"]["code"]
            print(
                f"复用 {existing.relative_to(ROOT)}"
                f"（source_sha256 与 PDF 一致，parser {PARSER_VERSION}）\n"
                f"  解析是确定性的，重跑只会刷新 extracted_at 并改变 parsed 哈希，"
                f"把既有 L4 分析判成陈旧 —— 需要强制重解析用 --reparse\n"
                f"  恒等式自检：" + "  ".join(f"{k}={v}" for k, v in parsed["checks_summary"].items())
            )
            if parsed["checks_summary"]["fail"]:
                raise SystemExit("既有 parsed 存在恒等式 fail，坏数据不得流向下游")
            return code, existing

    parsed = parse_pdf(pdf_path)
    parse_report._validate(parsed)
    parse_report._report(parsed)
    code = parsed["meta"]["code"] or pdf_path.stem
    out_path = PARSED_DIR / f"parsed_{code}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(parsed, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n已落盘：{out_path.relative_to(ROOT)}")
    if parsed["checks_summary"]["fail"]:
        raise SystemExit("恒等式校验存在 fail，坏数据不得流向下游")
    return code, out_path


def stage_figures(parsed_path: Path, code: str, dpi: int) -> Path:
    """L3 在内存里现算指标 + L5 出固定图表集。"""
    print(f"\n=== [2/3] L5 出图 {code} ===")
    parsed = json.loads(parsed_path.read_text(encoding="utf-8"))
    out_dir = FIGURES_DIR / code
    font = charts.setup_fonts()
    written = charts.build_all(parsed, out_dir, dpi=dpi)
    print(f"中文字体 {font}，{len(written)} 张图 → {out_dir.relative_to(ROOT)}/")
    return out_dir


def _analysis_brief(code: str, parsed_path: Path, reason: str) -> None:
    """流水线在 L4 停机时，打印续跑所需的全部信息（这一层必须由 Claude Code 亲自做）。"""
    findings_path = ANALYSIS_DIR / f"findings_{code}.json"
    print(f"\n{'=' * 68}")
    print(f"流水线在 L4 停机：{reason}")
    print(f"{'=' * 68}")
    print(
        "L4 风险研判不由代码完成 —— 代码里没有任何大模型调用，判断由 Claude Code 在会话中\n"
        "亲自读 parsed 数据做出，产物是手写的 findings。请按下面的步骤续跑：\n"
        f"\n  1. 读 {parsed_path.relative_to(ROOT)}（三张合并报表原值，单位元）"
        f"\n     指标参考：python scripts/make_figures.py {code} --show-metrics"
        f"\n  2. 按 {SCHEMA_PATH.relative_to(ROOT)} 手写 {findings_path.relative_to(ROOT)}"
        f"\n     meta.parsed_sha256 必须填 {sha256_file(parsed_path)}"
        f"\n     item 证据的 value/page 可先填 0 占位"
        f"\n  3. python scripts/check_findings.py {code} --fill   # 回填真值并逐条回证"
        f"\n  4. python scripts/run_pipeline.py {code}  # 门禁通过后自动出 HTML"
    )


def main() -> int:
    parser = argparse.ArgumentParser(
        description="一键跑完 解析 → 出图 → L4 门禁 → HTML 报告",
        epilog="示例：python scripts/run_pipeline.py data/宁德时代2025年年度报告.pdf",
    )
    parser.add_argument(
        "target",
        nargs="?",
        help="年报 PDF 路径 / data 下的文件名 / 股票代码；data/ 下只有一份 PDF 时可省略",
    )
    parser.add_argument(
        "--reparse",
        action="store_true",
        help="强制重新解析（会改变 parsed 哈希，既有 findings 将被判为陈旧分析）",
    )
    parser.add_argument("--dpi", type=int, default=150)
    parser.add_argument("--out", type=Path, help="报告输出路径，默认 reports/report_<code>.html")
    args = parser.parse_args()

    pdf_path = _resolve_pdf(args.target)
    code, parsed_path = stage_parse(pdf_path, args.reparse)
    figures_dir = stage_figures(parsed_path, code, args.dpi)

    print(f"\n=== [3/3] L4 门禁 → L6 汇编 HTML（{code}）===")
    out_path = args.out or REPORTS_DIR / f"report_{code}.html"
    rc = build_report.build_one(code, figures_dir, out_path)
    if rc == RC_MISSING_FINDINGS:
        _analysis_brief(code, parsed_path, "尚未产出 L4 风险研判")
        return rc
    if rc == RC_GATE_FAILED:
        _analysis_brief(code, parsed_path, "L4 门禁不通过（陈旧分析或证据回指不上）")
        return rc

    print(
        f"\n流水线完成：{pdf_path.name} → {out_path.relative_to(ROOT)}\n"
        f"  L1/L2 {parsed_path.relative_to(ROOT)} · "
        f"L5 {figures_dir.relative_to(ROOT)}/ · "
        f"L4 {(ANALYSIS_DIR / f'findings_{code}.json').relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
