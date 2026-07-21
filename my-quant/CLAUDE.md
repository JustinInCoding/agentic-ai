# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 项目定位

本地 A 股年报量化投研 CLI：把 `data/` 里的年报 PDF 解析成结构化三张表 → 出图 → 由 Claude Code 亲自做风险研判 → 汇编为单页 HTML 投研报告。

**核心硬约束**：本仓 Python 代码 **不得** 调用任何 LLM API（Anthropic / OpenAI / LangChain 等 SDK 皆禁用）。L4 研判层由 Claude Code 在会话内亲自完成，通过文件契约（`analysis/findings_<code>.json`）交回管线。这是与 `../ai-quant-cli` 的一致约定。

## 常用命令

```bash
# 环境
python3 -m venv .venv && source .venv/bin/activate
# 国内用户建议用镜像加速安装：
# pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
pip install -r requirements.txt

# 端到端（会在 L4 Gate 处停下等 Claude 写 findings）
python scripts/run_pipeline.py --code 300750 --years 3 --ocr auto

# 单步（调试用）
python scripts/parse_report.py --pdf data/xxx.pdf         # 只跑 L2
python scripts/make_figures.py --code 300750              # 只跑 L3
python scripts/build_report.py --code 300750              # 只跑 L5

# 测试
pytest                                                     # 全量
pytest tests/test_parsing.py                               # 单文件
pytest tests/test_parsing.py::test_tie_out -k balance      # 单用例
```

年数不足会 `exit 3`；findings 缺失/不合 schema 会 `exit 2`。这两个退出码在 `src/ai_quant/pipeline/run.py` 里是稳定语义，不要改。

## 分层与数据流

```
L1 ingest   data/*.pdf              →  PDFSource（code/year/文本层等元信息）
L2 parsing  extract + checks        →  data/parsed/<code>_<year>.json   (parsed/1.0)
L3 viz      matplotlib 固定 8 张图  →  figures/<code>/<fig_id>.png
L4 Claude   读 parsed，亲自研判     →  analysis/findings_<code>.json    (findings/1.0)
L5 report   Jinja2 + base64 图      →  reports/report_<code>.html
```

**依赖关系（重要）**：L4 **只依赖 L2**，不依赖 L3。L3 与 L4 并行、都消费 parsed，产物汇合于 L5。图变了不会影响结论；图缺失时 L5 降级为文字块、不 fail。

## L4 Gate 的角色

`pipeline/run.py` 在 L3 之后有一个 **人在环节点**：

- 若 `analysis/findings_<code>.json` 不存在 → 打印提示并 `exit 2`（等 Claude 介入）。
- 若存在但不符合 `schemas/findings.schema.json` → 也 `exit 2`。
- 合法才继续 L5。

**永远不要**在管线里加"降级出图凑报告"或伪造 findings 的兜底逻辑。gate 就是要卡住。

## 契约与 schema 演进

两份 JSON Schema 是跨层唯一真理：

- `schemas/parsed.schema.json` — L2 生产、L3/L4/L5 消费
- `schemas/findings.schema.json` — L4（Claude）生产、L5 消费

改字段等于改协议：**必须** 同步升 `schema_version`（例如 `parsed/1.0` → `parsed/1.1`），并同时更新所有生产端与消费端。不要向后兼容旧 schema——直接重跑管线代价很低。

### findings 的三条硬规则（L5 校验依据）
1. `risks[*]` / `strengths[*]` 的 `id` 必须匹配 `^[RS][0-9]+$`。
2. `evidence_refs` 必须至少含一条指向 `parsed.*` 字段的引用（如 `income.revenue(2024)`）；`fig:<id>` 是可选的展示性引用。
3. 结论中**禁用**推荐性词汇（"买入/卖出/增持/减持/目标价"）。用"关注/留意/观察"替代。

L5 `report/build.py` 会做 `evidence_refs` 的存在性校验——引用了 parsed 中不存在的字段会直接 raise。

## 非显然的实现约定

- **单位归一在 L2 完成**：parsed 中所有金额必须是 CNY-元（`meta.unit == "元"`）。跨页混用"百万元 / 千元"由 `common.py::normalize_amount` 处理，别把归一延后到 L3/L5。
- **字段字典是硬编码 + 别名匹配**，不做 LLM 或模糊匹配。中文表头映射位于 `common.py::FIELD_DICT`。行业口径差异（金融业等）由 Claude 在 findings 里显式说明，而不是改 parser。
- **OCR 是页级、按需**：`--ocr auto` 时只对无文本层的页跑 Tesseract；触发过的页写入 `quality.ocr_pages[]`，L5 报告里会显式声明"含 OCR 数据"。默认关掉扫描件全 OCR，因为噪声会污染 parsed。
- **勾稽阈值 0.5%**（`checks.py::TIE_OUT_TOLERANCE`）。校验失败**不 raise**，只写入 `quality.tie_out_errors[]`。Claude 在 L4 看到勾稽错误时应当显著下调 `confidence`。
- **图 id 稳定**：`viz/charts.py::FIG_IDS` 是对外契约的一部分（findings 与 template 都引用），改名等于破坏契约。
- **可复现的入库策略**：`data/parsed/`、`figures/`、`reports/` 都是可复现产物，`.gitignore` 已排除。`analysis/` 默认入库，因为 findings 是 Claude 的判断、无法从代码复现。
- **中文字体出图约定**：图表层 `_setup_chinese_font()` 优先按字体名称探测加载（`PingFang SC` → `Heiti SC` → `Songti SC` → ...），回退到直接文件路径探测。修改字体探测逻辑必须保持**先名称后路径**顺序，这是适配 macOS/Linux/Windows 的正确策略。出图必须在非交互式后端（`matplotlib.use('Agg')`）运行。

## 与 ai-quant-cli 的关系

`../ai-quant-cli` 是同一教学脉络的参考实现（`agentic-ai/CLAUDE.md` 里有描述）。本目录 `my-quant` 是从零重做的版本，架构约定一致但代码独立。参考它的字段字典与 prompt 结构没问题，**不要**直接拷贝依赖或路径。
