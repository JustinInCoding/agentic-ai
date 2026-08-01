# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 当前状态：L0–L6 全链路已跑通

一键入口 `python scripts/run_pipeline.py data/宁德时代2025年年度报告.pdf` 已端到端验证：
年报 PDF → 三张合并报表 → `data/parsed/parsed_<code>.json` → 会计恒等式自检（32 条全 pass）
→ L3 指标 35 项零缺失 → L5 出图 9 张（`figures/300750/`，中文字体 PingFang SC）
→ L4 门禁校验 Claude 手写的 `analysis/findings_300750.json`（11 条风险结论 + 9 条三表勾稽
+ 6 项 unresolved，80 条 item 证据在 parsed 命中、40 条 derived 公式重算一致）
→ L6 汇编 `reports/report_300750.html`（约 1.4 MB，9 张图 base64 内嵌，单文件自包含）。

**编排器不会替 L4 做研判。** findings 缺失时以退出码 2 停机、门禁不通过（陈旧分析／证据回指不上）
以退出码 1 停机，两种情况都打印续跑四步提示（含要写进 `meta.parsed_sha256` 的当前哈希），
且一律不产出 HTML。Claude 写完 findings 后重跑同一条命令即可续到 L6。

**PDF 未变就不重新解析。** `parse_pdf` 每次都写新的 `extracted_at`，parsed 哈希随之改变，
会把已写好的 findings 判成陈旧分析。所以 `run_pipeline.py` 只在 `meta.source_sha256` 与 PDF
不符、或 `parser_version` 变化时才重解析；强制重解析用 `--reparse`（届时 findings 变陈旧是
正确行为，需要重新研判）。

`git status` 会显示一批 `D`（`src/ai_quant/**` 等）——那是一份早先的 `ai-quant-cli` 拷贝，
**已被有意删除，当前实现是从零重写的 `src/my_quant/**`**。不要 `git checkout` 把它们恢复回来。

现有唯一数据源：`data/宁德时代2025年年度报告.pdf`。已探测确认：232 页、35 个内嵌字体、
仅 5 张图片、正文为文本流 —— **有原生文本层，解析链路不需要 OCR。**
报表金额单位是**千元**，解析时统一换算为元。

## 系统的核心约束（改动前必读）

1. **判断与确定性计算严格分离。** Python 只做解析 / 校验 / 算比率 / 出图 / 汇编 HTML，全部确定性、可复现。财务风险研判由 Claude Code 在会话中亲自完成，产物是手写的 `analysis/findings_<code>.json`。
2. **代码里不得出现任何大模型调用。** 不引入 `anthropic` / `openai` 等 SDK，不读 API key，不加"自动分析"降级分支。分析层是人（Agent）在回路里，不是一次 HTTP 请求。
3. **L4 是流水线硬门禁。** `findings_<code>.json` 缺失、或其 `parsed_sha256` 与当前 parsed 文件不符（陈旧分析），流水线必须**停下并报错**，输出待分析提示，而不是生成一份没有分析的报告。
4. **宁可缺，不可错。** 科目映射不上就进 `unmapped[]` 并在报告里列出；数值缺失写 `null` 而不是 `0`（否则指标层会算出假比率）。不静默丢弃、不用默认值填坑。

## 分层与 DAG

```
data/*.pdf
  │
L0 Ingest    定位「合并」三表章节页区间 + 公司/代码/年度/单位   → 内存态
L1 Parse     抽表 → 跨页拼接 → 数值规范化 → 科目映射            → data/parsed/parsed_<code>.json
L2 Check     会计恒等式 / 期间列一致性（带容差）                → 写回 parsed.checks[]
L3 Metrics   确定性比率与可得期间同比                           → 纯函数，只在内存里
  │
L4 Analysis  ★ Claude Code 亲自读 parsed.json 研判              → analysis/findings_<code>.json
  │
L5 Figures   parsed + metrics                                   → figures/<code>/*.png
L6 Assemble  parsed + findings + figures                        → reports/report_<code>.html
```

**L3 刻意不写回 parsed。** 两个原因：findings 用 parsed 文件的 sha256 锁定分析新鲜度，灌回 metrics
会改哈希、把所有既有 findings 判成陈旧分析；`parsed.schema.json` 的 `additionalProperties:false`
也不接受多出来的 `metrics` 字段。所以 `metrics.compute(parsed)` 是纯函数，L5 与 L6 各自在内存里调用。

编排入口 `scripts/run_pipeline.py`；各层也可用 `scripts/{parse_report,make_figures,build_report}.py` 单独跑。

各层职责边界：L0 只定位不抽数；L2 只报 pass/warn/fail 不改数据；L3 只算不评价好坏；L5 出固定图表集，不按分析结论动态编图；L6 只汇编，不生成结论文本。

## 数据契约

`schemas/parsed.schema.json` 与 `schemas/findings.schema.json` 是全系统的宪法，改字段必须同步改 schema 和消费方。

**`data/parsed/parsed_<code>.json`**（L1→L4/L5）

```
meta:       { company, code, report_year, source_pdf, source_sha256,
              unit:"元", parser_version, extracted_at,
              anchors: 命中的报表标题原文 + 页码 }
statements: { balance_sheet | income_statement | cash_flow }
              periods: ["2025-12-31","2024-12-31"]
              items[]: { std_key, name_raw, values:{period→number|null}, page, confidence }
checks[]:   { rule, status:pass|warn|fail, expected, actual, diff, tolerance }
unmapped[]: { name_raw, values, page, has_value }
```

（这里没有 `metrics` 字段：L3 指标不落盘，见上文「L3 刻意不写回 parsed」。）

**`analysis/findings_<code>.json`**（L4→L6，Claude 手写）

```
meta:         { code, company, report_year, analyst:"claude-code",
                parsed_sha256, parsed_version, created_at, basis }
findings[]:   { id:"R-NN", category, severity:(info|low|medium|high|critical),
                claim, evidence[], reasoning, counterpoint?, confidence, related[] }
cross_checks[]: 同 finding 结构，id 为 "X-NN"，category 固定「勾稽验证」
conclusion:   { rating, rationale, key_monitorables[], disclaimer }
unresolved[]: { question, why_it_matters, where_to_look }
```

`evidence[]` 只有两种形态（schema 里是 oneOf，混写会校验失败）：

- `kind:"item"` —— 报表原值，`{ std_key, statement, period, value, unit:"元", page }`，必须能在 parsed 里按 `statement + std_key + period` 命中且 value/page 相符。
- `kind:"derived"` —— 推导指标，`{ metric, formula, period, value, unit }`。`formula` 是以 std_key 为变量的表达式，必须能由 parsed 重算出 value。**period 一律写年份**（如 `"2025"`），校验器会自动把资产负债表变量解析到 `2025-12-31`。

三条机械化的防幻觉闸门，由 `scripts/check_findings.py` 执行，不通过即以非零码退出、L6 不得出报告：

- 每条 finding / cross_check 至少挂一条 evidence（schema `minItems: 1`）。
- item 证据回指 parsed 命中，且 value 差 ≤1 元、page 完全一致。
- derived 证据的 formula 重算值与写入值一致（元容差 1，%/天/倍容差 0.005）。
- `meta.parsed_sha256` 必须等于当前 parsed 文件哈希，否则视为陈旧分析。

## 技术选型（及刻意不选的）

- 解析：**pdfplumber**（线框中文财报表格友好、纯 Python 免系统依赖）。刻意不用 camelot / tabula（需 Ghostscript / JVM）。
- 契约校验 jsonschema（`parse_report.py` 落盘前强制校验）；出图 matplotlib（不加 seaborn）；HTML 用 Jinja2，图片 base64 内嵌成单文件便于归档分享；编排用标准库 argparse（不引 Airflow / Prefect）；测试 pytest。

## 模块地图

```
src/my_quant/
  common.py              路径、哈希、数值/科目名规范化
  formula.py             以 std_key 为变量的安全求值器（AST，只允许 + - * / 与括号）
  metrics.py             L3 指标表（35 项）+ 同比 key 表，纯函数不落盘
  ingest/locate.py       L0 锚点定位（页码 + 页内 y 边界）
  parsing/extract.py     版面 → (科目名, 各期数值) 行
  parsing/mapping.py     中文科目 → std_key 别名词典
  parsing/assemble.py    装配 parsed_<code>.json（含单位换算、重复 std_key 消歧）
  parsing/checks.py      会计恒等式规则表
  viz/charts.py          L5 固定图表集（9 张）+ 中文字体探测
  report/build.py        L6 汇编：parsed + findings + figures → 单文件 HTML（只排版不产生判断）
  report/templates/report.html.j2  报告模板
scripts/run_pipeline.py  ★ 一键入口：L1/L2 → L5 → L4 门禁 → L6，各层实现全部复用下列脚本
scripts/parse_report.py  L1+L2 入口：解析 → schema 校验 → 落盘 → 自检报告
scripts/check_findings.py L4 门禁：findings 的 schema/新鲜度/证据回指/公式重算
scripts/make_figures.py  L5 入口：内存算 L3 指标 → 出图到 figures/<code>/
scripts/build_report.py  L6 入口：先过 L4 门禁（复用 check_findings），通过才出 HTML
```

`run_pipeline.py` 自己不实现任何一层，只管顺序、跳过策略与停机；门禁复用 `build_report.build_one`
的返回码（2 = findings 缺失，1 = 门禁不通过），解析复用 `parse_report._validate/_report`。
新增一层时把实现放进 `src/my_quant/`，入口脚本各管一层，编排器只加一段调用。

`formula.py` 是 L3 与 L4 共用的求值器：同一套语义保证「指标层算出来的」与「门禁重算出来的」不会有口径差。
区别只在 `strict`：L4 门禁 `strict=True` 遇缺失即抛错（让造假暴露），L3 `strict=False` 返回 `None`（让指标留白）。

## 常用命令

```bash
cd my-quant
python3 -m venv .venv && source .venv/bin/activate
# macOS 11 / x86_64 上 cryptography 没法源码编译（缺 Rust/OpenSSL），必须强制走 wheel
pip install --only-binary :all: -r requirements.txt

# 一键跑完 解析 → 出图 → L4 门禁 → HTML（推荐入口）
python scripts/run_pipeline.py data/宁德时代2025年年度报告.pdf
python scripts/run_pipeline.py 300750       # 也可用股票代码（经 parsed 的 source_pdf 指回原 PDF）
python scripts/run_pipeline.py              # data/ 下只有一份 PDF 时可省略参数
python scripts/run_pipeline.py 300750 --reparse   # 强制重解析：parsed 哈希会变，findings 随之陈旧

# 也可以逐层单独跑
python scripts/parse_report.py                       # 解析 data/ 下所有 PDF
python scripts/parse_report.py data/宁德时代2025年年度报告.pdf

python scripts/check_findings.py                     # 校验 analysis/ 下所有 findings
python scripts/check_findings.py 300750
python scripts/check_findings.py 300750 --fill        # 用 parsed 真值回填 item 证据的 value/page

python scripts/make_figures.py                       # 出图 figures/<code>/*.png
python scripts/make_figures.py 300750 --show-metrics  # 顺带打印 35 项 L3 指标与缺失格数

python scripts/build_report.py 300750                # 只汇编 HTML（仍会先过 L4 门禁）
```

退出码约定：恒等式 fail → `parse_report.py` / `run_pipeline.py` 非零退出；findings 缺失 → 2；
L4 门禁不通过 → 1。任一情况都不产出报告，避免坏数据或未经校验的结论流向下游。

手写 findings 时的正确姿势：item 证据的 `value`/`page` 先填 `0` 占位，写完跑一次 `--fill` 让脚本从 parsed
灌入真值；derived 证据必须自己写清 `formula`，靠脚本重算来抓手算笔误（首轮就抓到 4 处四舍五入误差）。

测试：

```bash
pytest
pytest tests/test_parsing.py
pytest tests/test_parsing.py::test_golden_consolidated_parse    # 跑真实 PDF，约 30s
```

## 产物与入库策略

`data/parsed/`、`figures/`、`reports/` 是可复现产物，已 gitignore。**`analysis/findings_*.json` 默认入库** —— 它是 Claude 的判断，不可由代码重算，丢了报告就无法复现。

## 已知易错点

- **母公司报表 vs 合并报表串了**是最致命的错误：A 股年报两套报表紧邻排布，且边界常落在页面中间（本报告 p116 上半是母公司资产负债表、下半才开始合并利润表）。所以标题锚点必须匹配带编号的表头（`^\d+、合并...`，附注正文里也会出现同名词汇），区间必须带页内 y 坐标，命中标题原文与页码写进 `meta.anchors` 供肉眼复核。
- **行边界取自最左列的单元格矩形，不是文本行。** 长科目名会折行（"投资收益（损失以"－"号填列）"占两行文本、一个单元格），按文本行切会把续行当成独立科目并让数值列错位。折行行的矩形高约 28pt、单行约 17pt。
- **列边界取自表头行（"项目 期末余额 期初余额"）词组中心的两两中点**，恰好落在真实单元格边界上。用数字右边缘聚类会把左边界切进第二列，导致表头文字被并进科目名、期间标签丢失。部分页面的数值列压根没画矩形，所以列边界不能依赖矩形。
- 数值写法：千分位、`(1,234)` 表负、`—`/`–`/空的语义（缺失 vs 零）、单位千元需统一到"元"。**每股收益是元/股，不参与单位换算**（见 `mapping.UNSCALED_KEYS`）。
- 通用报表模板会出现同名空行（如银行业口径的"利息收入"在合并利润表里出现两次），`assemble.py` 按"保留有数值的那一条"消歧，被降级的行记入 `unmapped` 并标 `has_value=false`。
- 千元四舍五入会让合计与明细差 1 千元，恒等式 pass 容差取一个报表单位；32 条勾稽在本报告上全 pass，最大差额 1000 元。
- **matplotlib 中文字体三条规矩（出图一律遵守）：**
  1. 启动时探测系统中文字体（macOS 用 PingFang / Heiti），探测失败即 fail fast，不要输出一堆豆腐块。
  2. **图上文字只用中文、数字和 ASCII 符号。** 中文字体的字形集只覆盖 CJK + 拉丁，`▶ ✓ ↑ ▲ —` 这类 Dingbats/箭头一律缺字，画出来是豆腐块。要标记就用 `>>`、`+`、`-`。首轮就踩过：截断标记 `▶` 在 PingFang SC 里没有。
  3. **`charts.build_all` 把缺字 UserWarning 升级成异常**（`warnings.filterwarnings("error", message="Glyph .* missing from font")`）。matplotlib 缺字时默认只发警告照画，肉眼复核会漏；升级为异常才能让这类问题在出图时就炸出来。新增图表不要绕过这个 with 块。
- 当前只有 1 份 PDF、2 个期间：趋势与同业对比做不了。**不要编造历史数据或可比公司数字**，这类缺口一律进 `unresolved[]`。
- 报告须带免责声明：单一信息源、非投资建议、数值以年报原文为准。
