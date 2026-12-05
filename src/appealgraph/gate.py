"""
The quality gate (Phase 7): checks real assistant runs, and lets GitHub confirm the gate ran on the current code.

Rules (pinned by tests/test_human_gate.py, written by Archit first):
- evaluate(runs): passes only if there was at least one run, no run had made-up citations, every run looked up
  similar cases, every recommendation is settle / stand firm / pass to a human, and no run failed with an error.
  Returns (passed, reasons).
- write_report: counts only. No answer text goes into the report.
- fingerprint(folder): a code fingerprint (SHA-256 of every .py file's name and contents); any change gives a new one.
- check_report(report, current): refuses a report whose fingerprint differs from the current code ("rerun the gate"),
  or a report that did not pass.
"""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

RECOMMENDATIONS = ("settle", "stand firm", "pass to a human")


def evaluate(runs):
    if not runs:
        return False, ["no runs: the gate never passes when nothing was tested"]
    checks = [
        (sum(not r.get("citations_ok") for r in runs), "had made-up citations"),
        (sum("similar_cases" not in r.get("tool_calls", []) for r in runs), "did not look up similar cases"),
        (sum(r.get("recommendation") not in RECOMMENDATIONS for r in runs),
         "gave a recommendation outside settle / stand firm / pass to a human"),
        (sum(bool(r.get("error")) for r in runs), "failed with an error"),
    ]
    reasons = [f"{n} of {len(runs)} runs {what}" for n, what in checks if n]
    return not reasons, reasons


def counts(runs):
    return {"runs": len(runs),
            "citations_ok": sum(bool(r.get("citations_ok")) for r in runs),
            "looked_up_similar_cases": sum("similar_cases" in r.get("tool_calls", []) for r in runs),
            "looked_up_clauses": sum("clause_info" in r.get("tool_calls", []) for r in runs),
            "asked_for_chance": sum("outcome_chance" in r.get("tool_calls", []) for r in runs),
            "recommendations": {rec: sum(r.get("recommendation") == rec for r in runs) for rec in RECOMMENDATIONS},
            "errors": sum(bool(r.get("error")) for r in runs)}


def write_report(path, runs, passed, reasons, fingerprint, model=""):
    report = {"passed": bool(passed), "reasons": list(reasons), "fingerprint": fingerprint, "model": model,
              "time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "counts": counts(runs)}
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def fingerprint(folder):
    folder = Path(folder)
    digest = hashlib.sha256()
    for file in sorted(folder.rglob("*.py")):
        if "__pycache__" in file.parts:
            continue
        digest.update(file.relative_to(folder).as_posix().encode())
        digest.update(b"\0")
        digest.update(file.read_bytes().replace(b"\r\n", b"\n"))
        digest.update(b"\0")
    return digest.hexdigest()


def check_report(report, current):
    if report.get("fingerprint") != current:
        raise ValueError("the assistant's code changed since the quality gate ran: rerun scripts/quality_gate.py")
    if not report.get("passed"):
        raise ValueError(f"the last quality gate run failed: {report.get('reasons')}")
