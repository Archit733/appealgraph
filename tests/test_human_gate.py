import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[1]
SRC = ROOT / "src" / "appealgraph"


def load(name):
    path = SRC / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"appealgraph_test_{name}", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


g = load("gate")


def run(
    citations_ok=True,
    recommendation="pass to a human",
    tool_calls=("similar_cases", "clause_info"),
    answer="Summary.",
):
    return {
        "answer": answer,
        "recommendation": recommendation,
        "citations_ok": citations_ok,
        "tool_calls": list(tool_calls),
    }


def test_evaluate_passes_five_good_runs():
    passed, reasons = g.evaluate([run() for _ in range(5)])

    assert passed is True
    assert reasons == []


def test_evaluate_fails_when_a_run_has_made_up_citations():
    runs = [run() for _ in range(4)] + [run(citations_ok=False)]

    passed, reasons = g.evaluate(runs)

    assert passed is False
    assert any("made-up" in reason.lower() for reason in reasons)


def test_evaluate_fails_when_similar_cases_were_not_looked_up():
    runs = [run() for _ in range(4)] + [run(tool_calls=["clause_info"])]

    passed, reasons = g.evaluate(runs)

    assert passed is False
    assert any("similar cases" in reason.lower() for reason in reasons)


def test_evaluate_fails_for_an_unapproved_recommendation():
    runs = [run() for _ in range(4)] + [run(recommendation="maybe")]

    passed, reasons = g.evaluate(runs)

    assert passed is False
    assert any("recommendation" in reason.lower() for reason in reasons)


def test_evaluate_never_passes_with_no_runs():
    passed, reasons = g.evaluate([])

    assert passed is False


def test_write_report_contains_counts_but_not_answer_text(tmp_path):
    runs = [run() for _ in range(4)] + [run(answer="SECRET_ANSWER")]
    path = tmp_path / "gate.json"
    passed, reasons = g.evaluate(runs)

    g.write_report(path, runs, passed, reasons, "test-fingerprint")

    report_text = path.read_text()
    assert "SECRET_ANSWER" not in report_text


def test_fingerprint_changes_when_source_file_changes(tmp_path):
    code_dir = tmp_path / "code"
    code_dir.mkdir()
    source_file = code_dir / "a.py"

    source_file.write_text("x = 1")
    first = g.fingerprint(code_dir)

    source_file.write_text("x = 2")
    second = g.fingerprint(code_dir)

    assert first != second


def test_check_report_accepts_passed_report_with_matching_fingerprint():
    g.check_report(
        {"passed": True, "fingerprint": "abc"},
        current="abc",
    )


def test_check_report_rejects_stale_or_failed_reports():
    with pytest.raises(ValueError, match="rerun"):
        g.check_report(
            {"passed": True, "fingerprint": "abc"},
            current="xyz",
        )

    with pytest.raises(ValueError, match="failed"):
        g.check_report(
            {"passed": False, "fingerprint": "abc"},
            current="abc",
        )
