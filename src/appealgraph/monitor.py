"""
Monitoring for the assistant service (Phase 7): reads the request diary and raises alerts and drift warnings.

Rules (pinned by tests/test_human_monitor.py, written by Archit first):
- read_trace: one entry per good JSON line; broken lines are skipped, never a crash.
- summarize: requests, answered, refused, made_up (answers whose citation check failed), and the share of answers
  that said "pass to a human" (out of answered requests).
- alerts: any made-up citation, or more than half of requests refused.
- drift: for one field (for example office), the total difference between the share of each value in recent claims
  and in the training claims, halved. 0 = same mix, 1 = completely different.
- drift_warning: only with at least 20 recent claims, and only above 0.3.
- compare_shadow / ready_to_switch: how a shadow version did, and whether it may replace the current one (at least
  20 claims compared, no made-up citations, no crashes).
"""

import json
from collections import Counter
from pathlib import Path

MIN_RECENT, DRIFT_LIMIT, REFUSED_LIMIT = 20, 0.3, 0.5
MIN_COMPARED = 20


def read_trace(path):
    entries = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if isinstance(item, dict):
            entries.append(item)
    return entries


def summarize(entries):
    answered = [e for e in entries if e.get("status") == "answered"]
    tools = Counter(t for e in answered for t in e.get("tool_calls", []))
    times = [e["ms"] for e in entries if isinstance(e.get("ms"), (int, float))]
    return {"requests": len(entries), "answered": len(answered),
            "refused": sum(e.get("status") == "refused" for e in entries),
            "made_up": sum(e.get("citations_ok") is False for e in answered),
            "pass_to_human_share": (sum(e.get("recommendation") == "pass to a human" for e in answered) / len(answered)
                                    if answered else 0.0),
            "tool_calls": dict(tools), "average_ms": round(sum(times) / len(times)) if times else None}


def alerts(summary):
    out = []
    if summary.get("made_up"):
        out.append(f"{summary['made_up']} answers had made-up citations (the safety net should have caught them)")
    if summary.get("requests") and summary.get("refused", 0) / summary["requests"] > REFUSED_LIMIT:
        out.append(f"more than half of requests were refused ({summary['refused']} of {summary['requests']})")
    return out


def drift(recent, baseline):
    if not recent or not baseline:
        return 0.0
    a, b = Counter(recent), Counter(baseline)
    return sum(abs(a[v] / len(recent) - b[v] / len(baseline)) for v in set(a) | set(b)) / 2


def drift_warning(recent, baseline, field, min_n=MIN_RECENT, limit=DRIFT_LIMIT):
    if len(recent) < min_n:
        return None
    score = drift(recent, baseline)
    if score <= limit:
        return None
    return (f"recent claims' {field} mix differs from training (drift {score:.2f} > {limit}): "
            "the earlier cases and the model may fit these claims less well")


def compare_shadow(entries):
    """How the shadow (new version) did against the current one, from diary lines where it ran."""
    ran = [e for e in entries if "shadow_recommendation" in e or "shadow_error" in e]
    answered = [e for e in ran if "agree" in e]
    return {"compared": len(ran), "agree_share": sum(bool(e["agree"]) for e in answered) / len(answered) if answered else 0.0,
            "shadow_made_up": sum(e.get("shadow_citations_ok") is False for e in answered),
            "shadow_errors": sum("shadow_error" in e for e in ran)}


def ready_to_switch(comparison, min_compared=MIN_COMPARED):
    """Ready only with at least 20 claims compared, no made-up citations and no crashes from the shadow."""
    reasons = []
    if comparison.get("compared", 0) < min_compared:
        reasons.append(f"only {comparison.get('compared', 0)} claims compared; need at least {min_compared}")
    if comparison.get("shadow_made_up"):
        reasons.append(f"{comparison['shadow_made_up']} shadow answers had made-up citations")
    if comparison.get("shadow_errors"):
        reasons.append(f"the shadow crashed {comparison['shadow_errors']} times")
    return not reasons, reasons

