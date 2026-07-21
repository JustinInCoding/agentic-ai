"""ai_quant: local A-share annual-report research pipeline.

分层：
    L0 pipeline   编排 DAG
    L1 ingest     PDF 发现与元信息
    L2 parsing    三表抽取 + 勾稽校验
    L3 viz        固定图表出图
    L4 (外部)     Claude Code 亲自研判 → analysis/findings_<code>.json
    L5 report     单页 HTML 汇编

约定：本包内任何模块都不得调用 LLM API。
"""

__version__ = "0.1.0"
