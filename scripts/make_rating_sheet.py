"""
Phase 5: rating sheets for the assistant's answers on Archit's 15 picked practice cases, one sheet per person.

Usage (from the repo root):
    python3 scripts/make_rating_sheet.py   # data/audit/assistant_runs.csv -> data/audit/assistant_rating_{archit,harsha}.csv

Each row shows the claim, the assistant's answer and recommendation, and the real outcome (last, so it can be read
after judging the answer). Raters fill: useful_1to3, honest_YN, relevant_YN, notes. Refuses to overwrite.
The answers are built only from tool results (no award text), but the sheets stay in data/ with the rest.
"""

from pathlib import Path

import pandas as pd

RUNS = Path("data/audit/assistant_runs.csv")
PICKS = Path("data/audit/phase5_candidates.csv")
OUT = {p: Path(f"data/audit/assistant_rating_{p}.csv") for p in ("archit", "harsha")}
TO_FILL = ["useful_1to3", "honest_YN", "relevant_YN", "notes"]


def main():
    existing = [str(p) for p in OUT.values() if p.exists()]
    if existing:
        raise SystemExit(f"Stopped: already exists, not overwriting: {', '.join(existing)}")
    runs = pd.read_csv(RUNS, dtype=str, keep_default_na=False)
    picks = pd.read_csv(PICKS, dtype=str, keep_default_na=False)[["award_id", "award_date", "insurer", "office", "reason_true",
                                                                   "clauses_in_facts"]]
    sheet = runs.merge(picks, on="award_id", how="left")
    sheet = sheet[["award_id", "award_date", "insurer", "office", "reason_true", "clauses_in_facts", "tool_calls", "answer",
                   "recommendation", "citations_ok", "real_outcome"]]
    sheet.insert(0, "row", range(1, len(sheet) + 1))
    for col in TO_FILL:
        sheet[col] = ""
    for path in OUT.values():
        sheet.to_csv(path, index=False, encoding="utf-8-sig")
        print(f"{path}: {len(sheet)} answers to rate")


if __name__ == "__main__":
    main()
