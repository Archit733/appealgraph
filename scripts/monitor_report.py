"""
Phase 7: a monitoring report from the service's request diary.

Usage (from the repo root):
    python3 scripts/monitor_report.py   # reads data/traces/service.jsonl

Prints: how many requests, answered, refused, made-up citations, the share that said "pass to a human", tool use and
average time; any alerts; and drift warnings comparing recent claims' office, reason and insurer with the training
claims (2004-10). Prints counts and category names only, never claim text (the diary holds none).
"""

import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]
TRACE = ROOT / "data" / "traces" / "service.jsonl"
DATA = ROOT / "data" / "awards_v4.csv"
FIELDS = {"office": "office", "reason": "reason_true", "insurer": "insurer"}  # diary field -> training column


def main():
    spec = importlib.util.spec_from_file_location("monitor", ROOT / "src" / "appealgraph" / "monitor.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    if not TRACE.exists():
        raise SystemExit(f"No diary yet at {TRACE}: start the service and send some claims first")
    entries = m.read_trace(TRACE)
    summary = m.summarize(entries)
    print("Summary:", summary)
    for alert in m.alerts(summary) or ["none"]:
        print("Alert:", alert)
    comparison = m.compare_shadow(entries)
    if comparison["compared"]:
        ready, reasons = m.ready_to_switch(comparison)
        print("Shadow:", comparison, "->", "READY to switch" if ready else "not ready: " + "; ".join(reasons))
    awards = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    train = awards[awards["group"].eq("train")]
    answered = [e for e in entries if e.get("status") == "answered"]
    for field, column in FIELDS.items():
        recent = [str(e.get(field, "")) for e in answered]
        baseline = train[column].tolist()
        warning = m.drift_warning(recent, baseline, field)
        print(f"Drift in {field}: {m.drift(recent, baseline):.2f} over {len(recent)} recent claims"
              + (f" -> WARNING: {warning}" if warning else (" (too few claims to judge)" if len(recent) < m.MIN_RECENT else "")))


if __name__ == "__main__":
    main()
