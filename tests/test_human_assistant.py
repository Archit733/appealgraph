import importlib.util
from pathlib import Path

import pytest

SRC = Path(__file__).parents[1] / "src" / "appealgraph"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SRC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a = load("assistant")


def scripted(*replies):
    """Return scripted model replies and record every message sequence."""
    seen = []
    queue = list(replies)

    def llm(messages):
        seen.append(messages)
        return queue.pop(0) if len(queue) > 1 else queue[0]

    llm.seen = seen
    return llm


TOOLS = {
    "similar_cases": lambda claim: [
        {"award_id": "A00012", "outcome": "ALLOWED", "why": "same clause 4.1"}
    ],
    "clause_info": lambda claim: [
        {"clause": "4.1", "wording": "pre-existing disease excluded", "kind": "meaning"}
    ],
    "outcome_chance": lambda claim: {
        "chance": 0.6, "low": 0.45, "high": 0.72, "warning": "weak evidence"
    },
}


def tools_with(*outcomes):
    cases = [
        {"award_id": f"A0000{i}", "outcome": outcome, "why": "same reason"}
        for i, outcome in enumerate(outcomes, start=1)
    ]
    return {**TOOLS, "similar_cases": lambda claim: cases}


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


def test_answer_claim_runs_requested_tool_and_returns_valid_answer():
    llm = scripted(
        {"tool": "similar_cases"},
        {"answer": "Award A00012 is similar.", "recommendation": "settle"},
    )
    result = a.answer_claim(_claim(), TOOLS, llm)
    assert result["tool_calls"] == ["similar_cases"]
    assert result["recommendation"] == "pass to a human"
    assert result["citations_ok"] is True
    assert "A00012" in result["answer"]


def test_answer_claim_ignores_unknown_tool_without_crashing():
    llm = scripted(
        {"tool": "made_up_tool"},
        {"tool": "similar_cases"},
        {"answer": "Award A00012 is similar.", "recommendation": "settle"},
    )
    result = a.answer_claim(_claim(), TOOLS, llm)
    assert "made_up_tool" not in result["tool_calls"]
    assert result["recommendation"] == "pass to a human"
    assert result["citations_ok"] is True


def test_answer_claim_retries_then_escalates_unsupported_case_citation():
    llm = scripted({"answer": "See award A09999.", "recommendation": "settle"})
    result = a.answer_claim(_claim(), TOOLS, llm)
    assert result["recommendation"] == "pass to a human"
    assert result["citations_ok"] is False


def test_answer_claim_stops_after_max_steps_and_escalates():
    llm = scripted({"tool": "similar_cases"})
    result = a.answer_claim(_claim(), TOOLS, llm, max_steps=3)
    assert len(llm.seen) <= 4
    assert result["recommendation"] == "pass to a human"


def test_answer_claim_rejects_invalid_recommendation():
    llm = scripted({"answer": "Fine.", "recommendation": "maybe"})
    result = a.answer_claim(_claim(), TOOLS, llm)
    assert result["recommendation"] == "pass to a human"


def test_answer_claim_passes_tool_results_but_not_raw_case_text_to_model():
    llm = scripted(
        {"tool": "similar_cases"},
        {"answer": "Award A00012 is similar.", "recommendation": "settle"},
    )
    a.answer_claim(_claim(), TOOLS, llm)
    model_input = str(llm.seen)
    assert "A00012" in model_input
    assert "pre_decision_text" not in model_input


def test_answer_claim_keeps_test_years_locked():
    llm = scripted({"answer": "Fine.", "recommendation": "settle"})
    with pytest.raises(ValueError, match="test"):
        a.answer_claim(_claim(claim_date="2014-03-01"), TOOLS, llm)

def test_settle_kept_when_four_of_five_similar_cases_were_won():
    llm = scripted(
        {"tool": "similar_cases"},
        {"answer": "Summary of the evidence.", "recommendation": "settle"},
    )
    tools = tools_with(
        "ALLOWED", "ALLOWED", "ALLOWED", "PARTLY_ALLOWED", "DISMISSED"
    )
    result = a.answer_claim(_claim(), tools, llm)
    assert result["recommendation"] == "settle"


def test_settle_escalated_when_fewer_than_four_similar_cases_were_won():
    llm = scripted(
        {"tool": "similar_cases"},
        {"answer": "Summary of the evidence.", "recommendation": "settle"},
    )
    tools = tools_with(
        "ALLOWED", "PARTLY_ALLOWED", "DISMISSED", "REMANDED", "CLOSED"
    )
    result = a.answer_claim(_claim(), tools, llm)
    assert result["recommendation"] == "pass to a human"


def test_stand_firm_kept_when_four_of_five_similar_cases_were_dismissed():
    llm = scripted(
        {"tool": "similar_cases"},
        {"answer": "Summary of the evidence.", "recommendation": "stand firm"},
    )
    tools = tools_with(
        "DISMISSED", "DISMISSED", "DISMISSED", "DISMISSED", "ALLOWED"
    )
    result = a.answer_claim(_claim(), tools, llm)
    assert result["recommendation"] == "stand firm"


def test_stand_firm_escalated_when_fewer_than_four_cases_were_dismissed():
    llm = scripted(
        {"tool": "similar_cases"},
        {"answer": "Summary of the evidence.", "recommendation": "stand firm"},
    )
    tools = tools_with(
        "DISMISSED", "ALLOWED", "PARTLY_ALLOWED", "NOT_ENTERTAINABLE", "CLOSED"
    )
    result = a.answer_claim(_claim(), tools, llm)
    assert result["recommendation"] == "pass to a human"


def test_firm_recommendation_escalated_when_similar_cases_were_not_requested():
    llm = scripted(
        {"answer": "Summary of the evidence.", "recommendation": "stand firm"},
    )
    result = a.answer_claim(_claim(), TOOLS, llm)
    assert result["recommendation"] == "pass to a human"

