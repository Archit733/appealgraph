"""
Phase 8, the drift study: how the claims in each period differ from the training claims (2004-10).

Usage (from the repo root):
    python3 scripts/drift_study.py --dry-run   # practice only: 2004-10 vs 2011-12; nothing logged or written
    python3 scripts/drift_study.py             # the one-time run on 2013-14 and 2016-17; logged

What it compares: the mix of office, reason, insurer and policy type, and how many source books each period comes
from. It uses inputs only: no outcomes, no model scores, no tuning. The win rates and model results for the test
years come from the final runs already logged in docs/test_runs.md, so nothing is scored twice.
Drift = monitor.drift (pinned by tests/test_human_monitor.py): half the total difference in shares; 0 = same mix,
1 = completely different. Awards with a guessed year are left out (rows_for), as in the final runs.
Prints and writes category names and counts only, never award text.
"""

import argparse
import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]
DATA = ROOT / "data" / "awards_v4.csv"
LOG = ROOT / "docs" / "test_runs.md"
DETAILS = ROOT / "docs" / "drift_study.md"
RUN_NAME = "drift study: input mix (office, reason, insurer, policy type)"
FIELDS = {"office": "office", "reason": "reason_true", "insurer": "insurer", "policy type": "policy_category"}
TOP = 3  # biggest share changes shown per field


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "src" / "appealgraph" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


f, m, e = load("features"), load("monitor"), load("evaluate")


def values(rows, column):
    return [v.strip() or "(not known)" for v in rows[column].astype(str)]


def biggest_changes(recent, baseline, top=TOP):
    """The values whose share changed most, as (value, share before, share now)."""
    a, b = pd.Series(baseline).value_counts(normalize=True), pd.Series(recent).value_counts(normalize=True)
    both = pd.concat([a, b], axis=1).fillna(0.0)
    both.columns = ["before", "now"]
    both["change"] = (both["now"] - both["before"]).abs()
    return [(v, r.before, r.now) for v, r in both.sort_values("change", ascending=False).head(top).iterrows()]


def compare(periods, pairs):
    results, lines = {}, []
    for name, rows in periods.items():
        results[f"{name}: n"] = len(rows)
        results[f"{name}: books"] = rows["source_file"].nunique()
    for before, now in pairs:
        lines += [f"\n### {now} compared with {before}", "", "| field | drift | biggest changes (share before → now) |",
                  "|---|---|---|"]
        for label, column in FIELDS.items():
            recent, baseline = values(periods[now], column), values(periods[before], column)
            score = m.drift(recent, baseline)
            results[f"{now} vs {before}: {label} drift"] = round(score, 3)
            changes = "; ".join(f"{v} {b:.0%} → {n:.0%}" for v, b, n in biggest_changes(recent, baseline))
            lines.append(f"| {label} | {score:.2f} | {changes} |")
    return results, lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    dry = parser.parse_args().dry_run
    if not dry and LOG.exists() and RUN_NAME in e._logged_models(LOG.read_text()):
        raise SystemExit("Stopped: the drift study was already run on the test years. It runs once.")

    awards = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    train = f.rows_for(awards, "train")
    if dry:
        periods = {"2004-10": train, "2011-12": f.rows_for(awards, "val")}
        pairs = [("2004-10", "2011-12")]
    else:
        periods = {"2004-10": train, "2013-14": f.rows_for(awards, "test", allow_test=True),
                   "2016-17": f.rows_for(awards, "shifted", allow_test=True)}
        pairs = [("2004-10", "2013-14"), ("2004-10", "2016-17"), ("2013-14", "2016-17")]

    results, lines = compare(periods, pairs)
    print("\n".join(f"{k}: {v}" for k, v in results.items()))
    print("\n".join(lines))
    if dry:
        print("\nDry run only: nothing logged or written. The test years were not touched.")
        return
    e.log_test_run(LOG, RUN_NAME, results, note="inputs only (no outcomes, no scores); guessed years left out")
    head = ["# Drift study: details (one-time run)", "",
            f"Written by `scripts/drift_study.py`; logged in `docs/test_runs.md` as \"{RUN_NAME}\".",
            "Inputs only: no outcomes and no model scores. Drift: 0 = same mix, 1 = completely different.", "",
            "| period | awards | source books |", "|---|---|---|"]
    head += [f"| {p} | {results[f'{p}: n']} | {results[f'{p}: books']} |" for p in periods]
    DETAILS.write_text("\n".join(head + lines) + "\n", encoding="utf-8")
    print(f"\nLogged in {LOG}; details in {DETAILS}. Do not run again.")


if __name__ == "__main__":
    main()
