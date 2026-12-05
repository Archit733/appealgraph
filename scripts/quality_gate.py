"""
Phase 7: the quality gate, laptop half. Runs the real assistant (local Qwen) on 5 fixed practice cases and writes
docs/gate_report.json (counts only, plus a fingerprint of src/appealgraph).

Usage (from the repo root), before merging any change to src/appealgraph:
    python3 scripts/quality_gate.py

The 5 cases are the first 5 of Archit's picked 2011-12 cases (data/audit/phase5_candidates.csv), facts left out.
Exits with an error if the gate fails. GitHub then checks the report with scripts/check_gate.py.
"""

import importlib.util
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]
REPORT = ROOT / "docs" / "gate_report.json"
SRC = ROOT / "src" / "appealgraph"
N_CASES = 5


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main():
    ra = load(ROOT / "scripts" / "run_assistant.py", "run_assistant")
    g = load(SRC / "gate.py", "gate")
    awards = pd.read_csv(ROOT / ra.DATA, dtype=str, keep_default_na=False)
    awards = ra.c.add_clause_columns(awards[awards["group"].isin(["train", "val"]) & ra.lc.is_split(awards)])  # 2004-12 only
    table = pd.read_csv(ROOT / ra.TABLE, dtype=str, keep_default_na=False)
    predict = ra.make_predict(awards)
    tools = {"similar_cases": lambda claim: ra.t.similar_cases(claim, awards, k=5),
             "clause_info": lambda claim: ra.t.clause_info(claim, table),
             "outcome_chance": lambda claim: ra.t.outcome_chance(claim, predict)}
    llm = ra.a.ollama_llm(ra.MODEL)
    picks = pd.read_csv(ROOT / ra.PICKS, dtype=str, keep_default_na=False)
    picks = picks[picks["pick_YN"].eq("Y")].sort_values("row", key=lambda r: r.astype(int)).head(N_CASES)
    picks = picks.merge(awards[["text_sha1", "policy_category"]], on="text_sha1")

    runs = []
    for p in picks.itertuples():
        claim = {"claim_date": p.award_date, "insurer": p.insurer, "office": p.office, "policy_category": p.policy_category,
                 "reason": p.reason_true, "clauses": p.clauses_in_facts, "facts": ""}
        try:
            runs.append(ra.a.answer_claim(claim, tools, llm))
        except Exception as error:  # a crash is a gate failure, recorded without any claim text
            runs.append({"error": type(error).__name__, "tool_calls": [], "citations_ok": False})
    passed, reasons = g.evaluate(runs)
    report = g.write_report(REPORT, runs, passed, reasons, g.fingerprint(SRC), model=ra.MODEL)
    print(f"Quality gate {'PASSED' if passed else 'FAILED'} on {len(runs)} practice cases; counts: {report['counts']}")
    for reason in reasons:
        print("  -", reason)
    print(f"Report: {REPORT} (commit it with your change)")
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
