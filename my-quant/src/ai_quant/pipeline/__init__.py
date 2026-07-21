"""L0 Orchestrator: DAG 编排。

阶段：
    ingest → parse+checks → figures → GATE(findings) → report

Gate 语义：
    - analysis/findings_<code>.json 不存在 → exit 2 并提示 Claude 分析
    - 存在但不合 findings/1.0 schema → exit 2

年数策略：
    - --years N（默认 3）；parsed 少于 N 年 → fail-fast，不出报告
"""

from .run import run_pipeline, EXIT_OK, EXIT_GATE_BLOCKED, EXIT_INPUT_INSUFFICIENT  # noqa: F401
