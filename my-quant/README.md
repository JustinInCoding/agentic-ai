# my-quant

本地 A 股年报量化投研 CLI。把 `data/` 里的年报 PDF 解析成结构化三张表 → 出图 → 由 Claude Code 亲自做风险研判 → 汇编为单页 HTML 投研报告。

## 特点
- **代码不调 LLM**。判断类工作交给 Claude Code 在会话内完成，通过 `analysis/findings_*.json` 文件契约回落到管线。
- **确定性可复现**：同一 PDF + 同一版本 → 同一份 parsed 与图。
- **单页 HTML 报告**：图片 base64 内嵌，无外链依赖，A4 打印友好。

## 分层
```
L1 ingest → L2 parsing → L3 viz ─┐
                     └─ L4 (Claude, findings.json) ─┴─→ L5 report.html
```

## 快速开始
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# 把年报 PDF 放入 data/
python scripts/run_pipeline.py --code 300750 --years 3
# 首次会在 L4 Gate 停下；按提示由 Claude 写入 analysis/findings_300750.json 后重跑
```

## 目录
```
data/                原始 PDF
data/parsed/         L2 产物 (schema: parsed/1.0)
figures/<code>/      L3 图表
analysis/            L4 findings (由 Claude Code 写入, schema: findings/1.0)
reports/             L5 HTML 报告
prompts/             给 Claude 的操作手册
schemas/             JSON Schema 契约
src/ai_quant/        Python 包
scripts/             CLI 入口
```

见 `CLAUDE.md` 与 `prompts/analysis_request.md`。
