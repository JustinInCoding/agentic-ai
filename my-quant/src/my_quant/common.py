"""路径、哈希、数值/名称规范化等无业务判断的公用件。"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data"
PARSED_DIR = DATA_DIR / "parsed"

PARSER_VERSION = "0.1.0"

# 全角 → 半角，供数值与科目名共用
_FULLWIDTH = str.maketrans(
    {
        "－": "-",
        "—": "-",
        "–": "-",
        "‐": "-",
        "﹣": "-",
        "，": ",",
        "．": ".",
        "（": "(",
        "）": ")",
        "％": "%",
        "\u3000": "",
        "\xa0": "",
    }
)

# 视为“该科目本期无数据”的占位符
_BLANK_TOKENS = {"", "-", "--", "---", "/", "N/A", "n/a", "不适用", "无"}

_NUMBER_RE = re.compile(r"^-?\d+(?:\.\d+)?$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def parse_number(raw: str | None) -> float | None:
    """把年报单元格文本解析为数值；无数据返回 None，绝不返回 0 兜底。

    识别千分位、全角负号、会计括号负数写法。
    """
    if raw is None:
        return None
    text = raw.translate(_FULLWIDTH).strip().replace(" ", "")
    if text in _BLANK_TOKENS:
        return None
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1]
    text = text.replace(",", "")
    if text.startswith("-"):
        negative, text = True, text[1:]
    if not _NUMBER_RE.match(text):
        return None
    value = float(text)
    return -value if negative else value


def normalize_name(raw: str) -> str:
    """科目名归一：去空白、统一标点，保留层级前缀（其中：/加：/减：）以便区分同名科目。"""
    return re.sub(r"\s+", "", raw.translate(_FULLWIDTH))


def strip_note(name: str) -> str:
    """剥掉括号注释与序号前缀，用于别名匹配。

    例：'二、营业利润(亏损以"-"号填列)' → '营业利润'
    中文数字序号必须带 '、' 或括号才算序号，否则会把
    '一年内到期的非流动资产'、'一般风险准备' 的首字误删。
    """
    text = normalize_name(name)
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"^[一二三四五六七八九十]+、", "", text)
    text = re.sub(r"^\d+[.、]", "", text)
    return text.strip("：: ")
