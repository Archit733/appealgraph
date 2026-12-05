import importlib.util
import inspect
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).parents[1] / "src" / "appealgraph"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SRC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


m = load("mcp_server")


def _tool_awards(*rows):
    """Rows: (award_id, award_date, insurer, office, reason, clauses, outcome)."""
    return pd.DataFrame(
        [
            {
                "award_id": award_id,
                "award_date": award_date,
                "period_year": int(award_date[:4]),
                "insurer": insurer,
                "office": office,
                "reason_true": reason,
                "clauses_in_facts": clauses,
                "outcome_true": outcome,
                "pre_decision_text": f"Synthetic pre-decision facts for {award_id}",
                "post_decision_text": f"Synthetic decision text for {award_id}",
            }
            for (
                award_id, award_date, insurer, office, reason, clauses, outcome
            ) in rows
        ]
    )


def _clause_table():
    return pd.DataFrame(
        [
            {
                "kind": "official",
                "clause": "4.1",
                "insurer": "Oriental Insurance",
                "valid_from": "2013-04-01",
                "valid_to": "2015-03-31",
                "seen_on": None,
                "wording": "official A",
                "source": "synthetic policy schedule",
                "note": "",
            },
            {
                "kind": "meaning",
                "clause": "4.1",
                "insurer": "public insurers (old standard Mediclaim)",
                "valid_from": None,
                "valid_to": None,
                "seen_on": None,
                "wording": "pre-existing disease excluded",
                "source": "synthetic general meaning",
                "note": "General meaning only; not insurer-specific official wording",
            },
        ]
    )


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


def _matching_awards():
    return _tool_awards(
        ("E", "2007-01-01", "Oriental Insurance", "DELHI", "PED", "4.1", "ALLOWED"),
        ("F", "2012-01-01", "Oriental Insurance", "DELHI", "PED", "4.1", "DISMISSED"),
    )


def _server(awards=None):
    return m.build_server(
        awards if awards is not None else _matching_awards(),
        _clause_table(),
        predict=lambda claim: (0.6, 0.45, 0.72),
        money_history=pd.DataFrame(),
    )


def test_mcp_server_exposes_exactly_the_four_expected_tools():
    server = _server()
    assert m.tool_names(server) == [
        "clause_info",
        "money_at_stake",
        "outcome_chance",
        "similar_cases",
    ]


def test_mcp_similar_cases_returns_only_awards_before_claim_date():
    server = _server()
    result = m.call(server, "similar_cases", _claim())
    ids = [r["award_id"] for r in result]
    assert "E" in ids
    assert "F" not in ids


def test_mcp_similar_cases_rejects_locked_test_year_without_override():
    server = _server()
    with pytest.raises(ValueError, match="test"):
        m.call(server, "similar_cases", _claim(claim_date="2014-03-01"))


def test_mcp_similar_cases_does_not_expose_raw_award_text():
    server = _server()
    result = m.call(server, "similar_cases", _claim())
    rendered = str(result)
    assert "Synthetic pre-decision facts" not in rendered
    assert "Synthetic decision text" not in rendered


def test_mcp_outcome_chance_warns_about_weak_evidence():
    server = _server()
    result = m.call(server, "outcome_chance", _claim())
    assert "weak evidence" in result["warning"].lower()


def test_mcp_server_refuses_http_transport():
    server = _server()
    with pytest.raises(ValueError, match="stdio"):
        m.serve(server, transport="http")


def test_mcp_server_takes_no_embedding_function():
    assert "embed" not in inspect.signature(m.build_server).parameters
