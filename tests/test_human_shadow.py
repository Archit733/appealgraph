import importlib.util
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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


s = load("service")
m = load("monitor")


def current(claim):
    return {
        "answer": "Current.",
        "recommendation": "pass to a human",
        "citations_ok": True,
        "tool_calls": ["similar_cases"],
        "tool_results": {},
    }


def shadow(claim):
    return {
        "answer": "Shadow.",
        "recommendation": "settle",
        "citations_ok": True,
        "tool_calls": ["similar_cases"],
        "tool_results": {},
    }


def crashing_shadow(claim):
    raise RuntimeError("shadow broke")


def _claim(**overrides):
    claim = {
        "claim_date": "2011-06-01",
        "insurer": "Oriental Insurance",
        "office": "DELHI",
        "reason": "PED",
        "clauses": "4.1",
        "facts": "short synthetic description of a pre-existing disease rejection",
    }
    claim.update(overrides)
    return claim


def _post(tmp_path, shadow_fn=None):
    app = s.create_app(
        answer_fn=current,
        trace_path=tmp_path / "trace.jsonl",
        shadow_fn=shadow_fn,
    )
    client = TestClient(app)
    response = client.post("/claim", json=_claim())
    return response, tmp_path / "trace.jsonl"


def _diary_line(path):
    lines = path.read_text().splitlines()
    assert len(lines) == 1
    return json.loads(lines[0])


def test_user_receives_current_recommendation_not_shadow_recommendation(tmp_path):
    response, _ = _post(tmp_path, shadow_fn=shadow)

    assert response.status_code == 200
    assert response.json()["recommendation"] == "pass to a human"


def test_shadow_details_do_not_leak_into_public_response(tmp_path):
    response, _ = _post(tmp_path, shadow_fn=shadow)

    assert response.status_code == 200
    assert set(response.json()) == {
        "answer",
        "recommendation",
        "citations_ok",
        "tool_calls",
        "version",
        "request_id",
    }


def test_diary_records_shadow_recommendation_and_disagreement(tmp_path):
    response, trace_path = _post(tmp_path, shadow_fn=shadow)
    assert response.status_code == 200

    diary = _diary_line(trace_path)
    assert diary["shadow_recommendation"] == "settle"
    assert diary["agree"] is False


def test_shadow_crash_does_not_break_current_service(tmp_path):
    response, trace_path = _post(tmp_path, shadow_fn=crashing_shadow)

    assert response.status_code == 200
    assert response.json()["answer"] == "Current."
    diary = _diary_line(trace_path)
    assert "shadow_error" in diary


def test_without_shadow_diary_has_no_shadow_recommendation(tmp_path):
    response, trace_path = _post(tmp_path)

    assert response.status_code == 200
    diary = _diary_line(trace_path)
    assert "shadow_recommendation" not in diary


def line(agree=True, shadow_ok=True, error=None):
    e = {
        "status": "answered",
        "recommendation": "pass to a human",
        "citations_ok": True,
        "shadow_recommendation": (
            "pass to a human" if agree else "settle"
        ),
        "shadow_citations_ok": shadow_ok,
        "agree": agree,
    }
    if error:
        e["shadow_error"] = error
    return e


def test_compare_shadow_counts_comparisons_and_agreement_share():
    entries = [line(), line(), line(), line(agree=False)]

    comparison = m.compare_shadow(entries)

    assert comparison["compared"] == 4
    assert comparison["agree_share"] == pytest.approx(0.75)


def test_shadow_is_ready_after_twenty_five_clean_comparisons():
    comparison = m.compare_shadow([line() for _ in range(25)])

    ready, reasons = m.ready_to_switch(comparison)

    assert ready is True
    assert reasons == []


def test_shadow_is_not_ready_with_fewer_than_twenty_comparisons():
    comparison = m.compare_shadow([line() for _ in range(10)])

    ready, reasons = m.ready_to_switch(comparison)

    assert ready is False
    assert any("20" in reason for reason in reasons)


def test_shadow_is_not_ready_when_any_made_up_citation_occurs():
    entries = [line() for _ in range(24)] + [line(shadow_ok=False)]
    comparison = m.compare_shadow(entries)

    ready, reasons = m.ready_to_switch(comparison)

    assert ready is False
    assert any("made-up" in reason.lower() for reason in reasons)
