import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).parents[1] / "src" / "appealgraph"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SRC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


t = load("tools")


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


# A. Similar cases

def test_similar_cases_returns_only_awards_before_claim_date():
    awards = _tool_awards(
        ("E", "2007-01-01", "Oriental Insurance", "DELHI", "PED", "4.1", "ALLOWED"),
        ("F", "2012-01-01", "Oriental Insurance", "DELHI", "PED", "4.1", "DISMISSED"),
    )
    result = t.similar_cases(_claim(), awards, k=5)
    ids = [item["award_id"] for item in result]
    assert "E" in ids
    assert "F" not in ids


def test_similar_cases_does_not_return_raw_case_text():
    awards = _tool_awards(
        ("E", "2007-01-01", "Oriental Insurance", "DELHI", "PED", "4.1", "ALLOWED"),
    )
    result = t.similar_cases(_claim(), awards, k=5)
    assert result
    assert all("pre_decision_text" not in item for item in result)
    assert all("post_decision_text" not in item for item in result)


def test_similar_cases_explains_shared_clause():
    awards = _tool_awards(
        ("E", "2007-01-01", "Oriental Insurance", "DELHI", "PED", "4.1", "ALLOWED"),
    )
    result = t.similar_cases(_claim(), awards, k=5)
    e = next(item for item in result if item["award_id"] == "E")
    assert "4.1" in e["why"]


def test_similar_cases_rejects_locked_test_year_without_override():
    awards = _tool_awards(
        ("E", "2007-01-01", "Oriental Insurance", "DELHI", "PED", "4.1", "ALLOWED"),
    )
    with pytest.raises(ValueError, match="test"):
        t.similar_cases(_claim(claim_date="2014-03-01"), awards, k=5)


# B. Clause wording

def _clause_table():
    return pd.DataFrame(
        [
            {
                "kind": "official", "clause": "4.1",
                "insurer": "Oriental Insurance",
                "valid_from": "2013-04-01", "valid_to": "2015-03-31",
                "seen_on": None, "wording": "official A",
                "source": "synthetic policy schedule", "note": "",
            },
            {
                "kind": "meaning", "clause": "4.1",
                "insurer": "public insurers (old standard Mediclaim)",
                "valid_from": None, "valid_to": None, "seen_on": None,
                "wording": "pre-existing disease excluded",
                "source": "synthetic general meaning",
                "note": "General meaning only; not insurer-specific official wording",
            },
        ]
    )


def test_clause_info_prefers_official_wording_valid_on_claim_date():
    result = t.clause_info(_claim(claim_date="2014-06-01"), _clause_table())
    item = next(x for x in result if x["clause"] == "4.1")
    assert item["kind"] == "official"
    assert item["wording"] == "official A"


def test_clause_info_uses_meaning_not_out_of_period_official_wording():
    result = t.clause_info(_claim(claim_date="2010-06-01"), _clause_table())
    item = next(x for x in result if x["clause"] == "4.1")
    assert item["kind"] == "meaning"
    assert item["wording"] == "pre-existing disease excluded"
    assert item["wording"] != "official A"
    assert "not found for this period" in item["note"].lower()


def test_clause_info_returns_not_found_for_unknown_clause():
    result = t.clause_info(_claim(clauses="9.9"), _clause_table())
    item = next(x for x in result if x["clause"] == "9.9")
    assert item["kind"] == "not found"


# C. Chance of winning

def test_outcome_chance_keeps_chance_inside_interval():
    result = t.outcome_chance(_claim(), predict=lambda claim: (0.6, 0.45, 0.72))
    assert result["low"] <= result["chance"] <= result["high"]


def test_outcome_chance_warns_about_weak_evidence():
    result = t.outcome_chance(_claim(), predict=lambda claim: (0.6, 0.45, 0.72))
    assert "weak evidence" in result["warning"].lower()


# D. Unsupported citations

def test_unsupported_citations_accepts_ids_and_clauses_in_tool_results():
    answer = "See award A00012, which applied clause 4.1."
    tool_results = {
        "similar_cases": [{"award_id": "A00012"}],
        "clause_info": [{"clause": "4.1"}],
    }
    assert t.unsupported_citations(answer, tool_results) == []


def test_unsupported_citations_flags_award_id_not_in_tool_results():
    answer = "See award A09999."
    tool_results = {"similar_cases": [{"award_id": "A00012"}]}
    assert t.unsupported_citations(answer, tool_results) == ["A09999"]


def test_unsupported_citations_flags_clause_not_in_tool_results():
    answer = "Clause 4.3 applies."
    tool_results = {"clause_info": [{"clause": "4.1"}]}
    assert t.unsupported_citations(answer, tool_results) == ["4.3"]
