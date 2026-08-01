"""L4 门禁测试：findings 的证据必须真的能在 parsed 里回指命中。"""

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import check_findings  # noqa: E402

PARSED_PATH = ROOT / "data" / "parsed" / "parsed_300750.json"
FINDINGS_PATH = ROOT / "analysis" / "findings_300750.json"

pytestmark = pytest.mark.skipif(
    not PARSED_PATH.exists(), reason="需要先跑 scripts/parse_report.py 生成 parsed"
)


@pytest.fixture(scope="module")
def parsed() -> dict:
    return json.loads(PARSED_PATH.read_text(encoding="utf-8"))


@pytest.fixture
def findings() -> dict:
    return json.loads(FINDINGS_PATH.read_text(encoding="utf-8"))


def test_findings_matches_schema(findings):
    import jsonschema

    schema = json.loads((ROOT / "schemas" / "findings.schema.json").read_text(encoding="utf-8"))
    jsonschema.validate(findings, schema)


def test_every_evidence_traces_back_to_parsed(findings, parsed):
    problems, _ = check_findings.check(findings, parsed, PARSED_PATH, fill=False)
    assert problems == []


def test_tampered_item_value_is_caught(findings, parsed):
    tampered = copy.deepcopy(findings)
    for finding in tampered["findings"]:
        for evidence in finding["evidence"]:
            if evidence["kind"] == "item":
                evidence["value"] *= 1.1
                break
        else:
            continue
        break
    problems, _ = check_findings.check(tampered, parsed, PARSED_PATH, fill=False)
    assert any("parsed 是" in p for p in problems)


def test_tampered_derived_value_is_caught(findings, parsed):
    tampered = copy.deepcopy(findings)
    for finding in tampered["findings"]:
        for evidence in finding["evidence"]:
            if evidence["kind"] == "derived":
                evidence["value"] += 5
                break
        else:
            continue
        break
    problems, _ = check_findings.check(tampered, parsed, PARSED_PATH, fill=False)
    assert any("重算是" in p for p in problems)


def test_stale_analysis_is_rejected(findings, parsed):
    stale = copy.deepcopy(findings)
    stale["meta"]["parsed_sha256"] = hashlib.sha256(b"other parsed").hexdigest()
    problems, _ = check_findings.check(stale, parsed, PARSED_PATH, fill=False)
    assert any("陈旧" in p for p in problems)


def test_formula_rejects_function_calls(parsed):
    values, pages = check_findings._index_parsed(parsed)
    with pytest.raises(check_findings.FindingsError):
        check_findings._eval_formula("abs(total_assets)", "2025", values, pages)


def test_balance_sheet_variable_resolves_to_period_end(parsed):
    values, pages = check_findings._index_parsed(parsed)
    # formula 里写年份，资产负债表变量要落到 2025-12-31 的时点值
    assert check_findings._eval_formula("total_assets", "2025", values, pages) == 974_827_544_000


def test_high_severity_findings_carry_evidence_and_reasoning(findings):
    severe = [
        f
        for f in findings["findings"] + findings["cross_checks"]
        if f["severity"] in {"high", "critical"}
    ]
    assert severe, "至少应有一条 high 级别结论，否则说明分析过于保守"
    for finding in severe:
        assert len(finding["evidence"]) >= 2, f"{finding['id']} 高风险结论证据不足"
        assert finding["reasoning"].strip()
