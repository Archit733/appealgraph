import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src" / "appealgraph"


def load(name):
    path = SRC / f"{name}.py"
    spec = importlib.util.spec_from_file_location(
        f"appealgraph_test_{name}", path
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {name}.py from {SRC}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


m = load("monitor")
f = load("features")


def entry(
    status="answered",
    recommendation="pass to a human",
    citations_ok=True,
    office="DELHI",
):
    return {
        "status": status,
        "recommendation": recommendation,
        "citations_ok": citations_ok,
        "tool_calls": ["similar_cases", "clause_info"],
        "office": office,
        "ms": 1000,
    }


def _feature_awards(*rows):
    """Rows: (award_id, insurer, office, year, category, reason, date, target)."""
    return pd.DataFrame(
        [
            {
                "award_id": award_id,
                "insurer": insurer,
                "office": office,
                "period_year": year,
                "policy_category": category,
                "reason_true": reason,
                "award_date": date,
                "target": target,
            }
            for award_id, insurer, office, year, category, reason, date, target in rows
        ]
    )


def test_read_trace_skips_malformed_json_lines(tmp_path):
    path = tmp_path / "service.jsonl"
    first = entry()
    second = entry(status="refused", recommendation="settle", office="MUMBAI")
    path.write_text(
        json.dumps(first) + "\n" + "not json\n" + json.dumps(second) + "\n"
    )

    result = m.read_trace(path)

    assert len(result) == 2
    assert result[0] == first
    assert result[1] == second


def test_summarize_counts_requests_answered_and_refused():
    entries = [entry() for _ in range(3)] + [entry(status="refused")]

    summary = m.summarize(entries)

    assert summary["requests"] == 4
    assert summary["answered"] == 3
    assert summary["refused"] == 1


def test_summarize_counts_made_up_citations():
    entries = [entry() for _ in range(2)] + [entry(citations_ok=False)]

    summary = m.summarize(entries)

    assert summary["made_up"] == 1


def test_summarize_calculates_pass_to_human_share_over_answered_requests():
    entries = [entry() for _ in range(3)] + [entry(recommendation="settle")]

    summary = m.summarize(entries)

    assert summary["pass_to_human_share"] == pytest.approx(0.75)


def test_alerts_returns_empty_list_for_healthy_summary():
    summary = m.summarize([entry() for _ in range(4)])

    assert m.alerts(summary) == []


def test_alerts_warns_when_made_up_citation_is_present():
    entries = [entry() for _ in range(3)] + [entry(citations_ok=False)]
    summary = m.summarize(entries)

    alerts = m.alerts(summary)

    assert any("made-up" in alert.lower() for alert in alerts)


def test_alerts_warns_when_more_than_half_of_requests_are_refused():
    entries = [entry()] + [entry(status="refused") for _ in range(3)]
    summary = m.summarize(entries)

    alerts = m.alerts(summary)

    assert any("refused" in alert.lower() for alert in alerts)


def test_drift_detects_changed_office_mix_and_warns_after_twenty_claims():
    recent = ["A"] * 20
    baseline = ["A"] * 50 + ["B"] * 50

    assert m.drift(recent, baseline) == pytest.approx(0.5)
    warning = m.drift_warning(recent, baseline, field="office")
    assert warning is not None
    assert "office" in warning.lower()


def test_drift_is_zero_for_matching_office_mix():
    recent = ["A"] * 10 + ["B"] * 10
    baseline = ["A"] * 50 + ["B"] * 50

    assert m.drift(recent, baseline) == pytest.approx(0.0)
    assert m.drift_warning(recent, baseline, field="office") is None


def test_drift_warning_is_suppressed_with_fewer_than_twenty_recent_claims():
    recent = ["A"] * 5
    baseline = ["A"] * 50 + ["B"] * 50

    assert m.drift_warning(recent, baseline, field="office") is None


def test_serving_features_match_the_training_row_for_the_same_2007_case():
    awards = _feature_awards(
        ("A", "X", "DELHI", 2005, "HEALTH", "PED", "2005-01-01", 1),
        ("B", "X", "DELHI", 2006, "HEALTH", "PED", "2006-01-01", 0),
        ("C", "X", "MUMBAI", 2007, "HEALTH", "PED", "2007-01-01", 1),
    )
    claim = {
        "claim_date": "2007-01-01",
        "insurer": "X",
        "office": "MUMBAI",
        "policy_category": "HEALTH",
        "reason": "PED",
    }
    awards_without_2007_one = awards.iloc[:2].copy()

    served = f.features_for_claim(claim, awards_without_2007_one)
    trained = f.build_features(awards).iloc[2]

    pd.testing.assert_series_equal(
        served.astype(object),
        trained.astype(object),
        check_names=False,
    )
