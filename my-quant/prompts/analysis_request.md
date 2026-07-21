# L4 分析请求 — 交给 Claude Code 亲自完成

你正在协助本地量化投研管线的 **L4 研判层**。此文件是给你（Claude Code）读的操作手册。
**Python 脚本不会调用任何 LLM API**，你的产出通过文件契约交付。

## 你要做什么

1. 读取 `data/parsed/<code>_<year>.json`（多年，schema: `parsed/1.0`）。
2. 可选参考 `figures/<code>/` 下的图作为佐证的视觉指引（**你的结论必须落到 parsed 里的字段，而不是图上"看出来"**）。
3. 输出 `analysis/findings_<code>.json`，严格符合 `schemas/findings.schema.json`（`findings/1.0`）。

## 硬约束

- **每条 `risks[*]` / `strengths[*]` 的 `evidence_refs` 至少含一条 `parsed.*` 字段路径**，例如 `income.revenue(2024)`、`balance.accounts_receivable(2023..2024)`。`fig:<id>` 是可选的展示性引用。
- 不引用 parsed 中不存在的字段（L5 会做存在性校验，缺失会直接 fail 报告构建）。
- **禁用词**：不得出现"买入""卖出""增持""减持""目标价"等推荐性表述。用"关注""留意""观察"替代。
- `thesis` ≤ 400 字，一句话总观点。
- `confidence` ∈ [0,1]，反映你对结论稳健性的自评；数据勾稽有误时应显著下调。
- 遇到解释不清或数据缺失，写入 `unresolved_questions[]`，**不要编造数字**。

## 建议关注的维度

- 收入/利润增长质量（增速 vs 现金流匹配）
- ROE 三因子拆解（杜邦）
- 应收/存货周转与其占比变化
- 有息负债与利息保障
- 经营现金流质量、净现比、自由现金流方向
- 资本开支强度与在建工程 → 固定资产结转
- 商誉/无形资产减值风险
- 审计意见类型（若能从 meta 或原文定位）

## 输出位置

写入 `analysis/findings_<code>.json`。写完后重跑：

```bash
python scripts/run_pipeline.py --code <code>
```

Gate 通过后 L5 会生成 `reports/report_<code>.html`。
