import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

SRC = Path(__file__).parents[1] / "src" / "appealgraph"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SRC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load("service")


def fake_answer(claim):
    return {
        "answer": "Summary.",
        "recommendation": "pass to a human",
        "citations_ok": True,
        "tool_calls": ["similar_cases"],
        "tool_results": {"similar_cases": []},
    }


def client(tmp_path, answer=fake_answer):
    app = s.create_app(
        answer_fn=answer,
        trace_path=tmp_path / "trace.jsonl",
    )
    return TestClient(app)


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


def test_health_endpoint_returns_ok(tmp_path):
    response = client(tmp_path).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_post_claim_returns_allowed_recommendation(tmp_path):
    response = client(tmp_path).post(
        "/claim", json=_claim()
    )
    assert response.status_code == 200
    assert response.json()["recommendation"] in {
        "settle",
        "stand firm",
        "pass to a human",
    }


def test_claim_response_has_exact_public_keys_and_hides_tool_results(tmp_path):
    response = client(tmp_path).post("/claim", json=_claim())
    assert response.status_code == 200
    assert set(response.json()) == {
        "answer",
        "recommendation",
        "citations_ok",
        "tool_calls",
        "version",
        "request_id",
    }
    assert "tool_results" not in response.json()


def test_post_claim_writes_one_trace_line_with_recommendation(tmp_path):
    response = client(tmp_path).post("/claim", json=_claim())
    assert response.status_code == 200

    trace_path = tmp_path / "trace.jsonl"
    lines = trace_path.read_text().splitlines()
    assert len(lines) == 1
    assert "pass to a human" in lines[0]


def test_trace_does_not_contain_claim_facts(tmp_path):
    response = client(tmp_path).post(
        "/claim", json=_claim(facts="SECRET_FACTS_TEXT")
    )
    assert response.status_code == 200

    trace = (tmp_path / "trace.jsonl").read_text()
    assert "SECRET_FACTS_TEXT" not in trace


def test_test_year_value_error_returns_bad_request(tmp_path):
    def locked(claim):
        raise ValueError("test years are locked")

    response = client(tmp_path, answer=locked).post("/claim", json=_claim())
    assert response.status_code == 400
    assert "test" in response.text.lower()


def test_claim_without_claim_date_is_rejected(tmp_path):
    claim = _claim()
    claim.pop("claim_date")

    response = client(tmp_path).post("/claim", json=claim)
    assert response.status_code in {400, 422}


def test_serve_refuses_non_local_host(tmp_path):
    app = s.create_app(
        answer_fn=fake_answer,
        trace_path=tmp_path / "trace.jsonl",
    )
    with pytest.raises(ValueError, match="local"):
        s.serve(app, host="0.0.0.0")
