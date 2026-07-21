"""Pipeline 主入口。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Sequence, Tuple
from jsonschema import validate, ValidationError

from ai_quant.parsing.extract import parse_pdf
from ai_quant.parsing.checks import run_checks
from ai_quant.viz.charts import render_all
from ai_quant.report.build import build_report, _load_schema


EXIT_OK = 0
EXIT_GATE_BLOCKED = 2   # findings 缺失/不合法：期望 Claude 介入
EXIT_INPUT_INSUFFICIENT = 3  # 覆盖年数不足


def discover_pdfs(code: str, data_dir: Path = Path("data")) -> list[Path]:
    """发现 data/ 目录下对应 code 的所有年报 PDF。

    匹配策略：
    1. 文件名包含 {code} → 直接匹配
    2. 文件名包含 NAME_TO_CODE 中已知公司名，且该公司对应 code → 匹配
    3. 如果还是没找到任何 → 扫描所有 PDF，尝试 probe，只保留能识别年份的
       （当用户指定 code，probe 会强制使用该 code，所以只保留一份/每份不同年份）
    """
    from ai_quant.ingest import NAME_TO_CODE, probe_pdf
    pdf_paths = []
    for pdf in data_dir.glob("**/*.pdf"):
        if pdf.name == ".gitkeep":
            continue
        # 策略1：文件名直接包含 code
        if code in pdf.name:
            pdf_paths.append(pdf)
            continue
        # 策略2：文件名包含已知公司名，对应 code
        matched = False
        for name_name, name_code in NAME_TO_CODE.items():
            if name_code == code and name_name in pdf.name:
                pdf_paths.append(pdf)
                matched = True
                break
        if matched:
            continue
    # 策略3：还是没找到 →  probe 每个 PDF 的元信息
    # 因为用户指定了 code，probe_pdf 会强制使用这个 code
    # 保留能成功探测到年份，按公司名称匹配度打分，每个年份保留匹配度最高的
    if not pdf_paths:
        candidates = []
        for pdf in data_dir.glob("*.pdf"):
            if pdf.name == ".gitkeep":
                continue
            try:
                src = probe_pdf(pdf, code=code)
                # 打分：公司名称在文件名中的匹配字符数
                score = 0
                if src.name:
                    score = sum(1 for ch in src.name if ch in pdf.name)
                candidates.append((pdf, src.year, score))
            except ValueError:
                continue
        # 按年份分组，每个年份保留打分最高的
        by_year: dict[int, tuple[int, Path]] = {}
        for pdf, year, score in candidates:
            if year not in by_year or score > by_year[year][0]:
                by_year[year] = (score, pdf)
        pdf_paths = [pdf for (score, pdf) in by_year.values()]
        pdf_paths.sort()
    return sorted(pdf_paths)


def extract_years_from_paths(pdf_paths: Sequence[Path]) -> list[int]:
    """尝试从文件名提取年份，找不到留空由解析阶段填充。"""
    # 简化策略：假设文件已经被用户放入，解析出能找到的所有年份
    years = []
    for path in pdf_paths:
        # 文件名中找四位数字
        import re
        matches = re.findall(r'(20\d{2})', path.name)
        if matches:
            # 取最后一个四位数字作为年份
            years.append(int(matches[-1]))
        else:
            years.append(None)
    return years


def run_pipeline(
    code: str,
    min_years: int = 2,
    ocr_mode: str = "auto",
    data_dir: Path = Path("data"),
    parsed_dir: Path = Path("data/parsed"),
    figures_dir: Path = Path("figures"),
    analysis_dir: Path = Path("analysis"),
    reports_dir: Path = Path("reports"),
) -> Tuple[int, str | None]:
    """跑通单只股票的完整管线。

    流程：
    1. 发现对应 code 的所有年报 PDF
    2. 对每份 PDF：解析 → 校验 → 写 parsed
    3. 收集所有已存在的 `data/parsed/{code}_*.json`，检查满足最少年数要求
    4. 加载所有 parsed → 生成图表 → 写 figures
    5. L4 Gate: 检查 findings 是否存在且合法
       - 缺失/不合法 → 打印提示并退出 EXIT_GATE_BLOCKED
       - 合法 → 继续
    6. 构建 HTML 报告 → 输出到 reports

    Returns:
        exit_code, output_path (None if blocked)
    """
    parsed_dir.mkdir(parents=True, exist_ok=True)

    # Step 1: 发现 PDF 并解析增量
    pdf_paths = discover_pdfs(code, data_dir)
    from ai_quant.ingest import probe_pdf
    from ai_quant.parsing.extract import parse_pdf

    for pdf_path in pdf_paths:
        print(f"正在解析: {pdf_path}")
        # 探测 PDF 元信息，构建 PDFSource
        src = probe_pdf(pdf_path, code=code)
        # parse_pdf 返回 [current_year, prior_year]
        parsed_years = parse_pdf(src, ocr_on_demand=(ocr_mode == "on" or ocr_mode == "auto"))
        for parsed in parsed_years:
            if any(parsed["financials"][sec] for sec in ("balance", "income", "cashflow")):
                parsed = run_checks(parsed)
                out_path = parsed_dir / f"{code}_{parsed['meta']['year']}.json"
                with open(out_path, "w", encoding="utf-8") as f:
                    json.dump(parsed, f, ensure_ascii=False, indent=2)
                print(f"  → 已保存: {out_path}, 覆盖率: {parsed['quality']['coverage']:.1%}")

    # Step 2: 收集所有已解析的 JSON
    pattern = f"{code}_*.json"
    existing_parsed = sorted(parsed_dir.glob(pattern))
    if not existing_parsed:
        print(f"错误：未找到任何已解析数据 {parsed_dir / pattern}")
        return EXIT_INPUT_INSUFFICIENT, None

    if len(existing_parsed) < min_years:
        print(f"输入不足：找到 {len(existing_parsed)} 年数据，要求最少 {min_years} 年")
        return EXIT_INPUT_INSUFFICIENT, None

    # 加载所有 parsed
    parsed_list: list[dict[str, Any]] = []
    for f in existing_parsed:
        with open(f, "r", encoding="utf-8") as fp:
            parsed_list.append(json.load(fp))

    # 按年份排序
    parsed_list.sort(key=lambda p: p["meta"]["year"])
    years = [p["meta"]["year"] for p in parsed_list]
    print(f"\n数据收集完成，共 {len(parsed_list)} 年数据: {years}")

    # Step 4: 生成图表
    out_fig_dir = figures_dir / code
    print(f"\n生成图表 → {out_fig_dir}")
    figure_paths = render_all(parsed_list, out_fig_dir)
    print(f"生成完成: {len(figure_paths)} 张图")

    # Step 5: L4 Gate 校验 findings
    findings_path = analysis_dir / f"findings_{code}.json"
    print(f"\nL4 Gate: 检查 {findings_path}")

    if not findings_path.exists():
        _print_gate_instructions(code)
        return EXIT_GATE_BLOCKED, None

    # 校验 schema
    try:
        with open(findings_path, "r", encoding="utf-8") as f:
            findings = json.load(f)
        schema_path = Path(__file__).resolve().parents[3] / "schemas" / "findings.schema.json"
        schema = _load_schema(schema_path)
        validate(instance=findings, schema=schema)
    except (json.JSONDecodeError, ValidationError, Exception) as e:
        print(f"L4 Gate: findings 校验失败: {e}")
        _print_gate_instructions(code)
        return EXIT_GATE_BLOCKED, None

    print(f"L4 Gate: findings 校验通过")

    # Step 6: 构建 HTML 报告
    print(f"\n生成 HTML 报告...")
    out_path = reports_dir / f"report_{code}.html"
    build_report(parsed_list, findings, figure_paths, out_path)

    print(f"\n✅ 全流程完成！报告输出: {out_path}")
    return EXIT_OK, str(out_path)


def _print_gate_instructions(code: str) -> None:
    """打印 L4 Gate 提示，指导 Claude 做风险研判。"""
    print("\n" + "="*70)
    print(f"🔍 L4 Gate 暂停: 需要 Claude Code 完成风险研判")
    print("="*70)
    print(f"""请依据 prompts/analysis_request.md 阅读:
  - data/parsed/{code}_*.json   (结构化财务数据)
  - figures/{code}/*.png        (趋势图表)

然后按 schemas/findings.schema.json 生成研判结论，写入:
  analysis/findings_{code}.json

完成后再次运行管线即可继续生成最终报告。
""")
    print("="*70)
