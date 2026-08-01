"""L3 指标与 L5 出图：指标口径必须与 L4 手写证据一致，图必须真的落盘。"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from my_quant import metrics  # noqa: E402
from my_quant.formula import FormulaError, evaluate, index_parsed  # noqa: E402

PARSED_PATH = ROOT / "data" / "parsed" / "parsed_300750.json"
FINDINGS_PATH = ROOT / "analysis" / "findings_300750.json"

pytestmark = pytest.mark.skipif(
    not PARSED_PATH.exists(), reason="需要先跑 scripts/parse_report.py 生成 parsed"
)


@pytest.fixture(scope="module")
def parsed() -> dict:
    return json.loads(PARSED_PATH.read_text(encoding="utf-8"))


def test_all_metrics_computable_on_real_report(parsed):
    computed = metrics.compute(parsed)
    holes = [
        f"{name}@{year}"
        for name, _unit, _f in metrics.METRICS
        for year, value in computed[name].items()
        if value is None
    ]
    assert holes == [], f"本报告应能算全 35 项指标，缺失：{holes}"


def test_metrics_agree_with_handwritten_derived_evidence(parsed):
    """L3 指标与 L4 证据共用 formula.py，两边对同一口径必须逐位吻合。"""
    findings = json.loads(FINDINGS_PATH.read_text(encoding="utf-8"))
    values, pages = index_parsed(parsed)
    checked = 0
    for group in ("findings", "cross_checks"):
        for finding in findings[group]:
            for evidence in finding["evidence"]:
                if evidence["kind"] != "derived":
                    continue
                recomputed = evaluate(
                    evidence["formula"], evidence["period"], values, pages, strict=False
                )
                assert recomputed is not None, f"{finding['id']} 的 {evidence['metric']} 算不出来"
                tol = 1.0 if evidence["unit"] == "元" else 0.005
                assert abs(recomputed - evidence["value"]) <= tol
                checked += 1
    assert checked >= 40


def test_lenient_mode_leaves_hole_instead_of_faking_zero(parsed):
    values, pages = index_parsed(parsed)
    assert evaluate("no_such_std_key * 2", "2025", values, pages, strict=False) is None
    with pytest.raises(FormulaError):
        evaluate("no_such_std_key * 2", "2025", values, pages, strict=True)


def test_build_all_writes_every_chart(parsed, tmp_path):
    from my_quant.viz import charts

    written = charts.build_all(parsed, tmp_path, dpi=72)
    assert len(written) == len(charts.CHART_SET)
    for path, _title in written:
        assert path.exists() and path.stat().st_size > 5_000, f"{path.name} 像是张空图"
