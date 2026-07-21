"""L2 Parsing: 三表抽取 + 勾稽校验。

不做任何主观判断，只输出确定性的结构化数据 + 质量指标。
"""

from .extract import parse_pdf  # noqa: F401
from .checks  import run_checks  # noqa: F401
