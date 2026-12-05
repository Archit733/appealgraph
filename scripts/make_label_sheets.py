"""
Make blank label sheets for the Phase 2 hand audit, with the parser's guesses hidden.

Usage (from the repo root):
    python3 scripts/make_label_sheets.py   # data/audit_sample.csv -> data/audit/labels_{archit,harsha}.csv

Both people get the same 30 awards first, then 35 different awards each.
Rows are matched later on text_sha1, because award_id can change when the parser is re-run.
Stops if a sheet already exists, so finished labels are never overwritten.
"""

import sys
from pathlib import Path

import pandas as pd

SAMPLE = Path("data/audit_sample.csv")
OUT = Path("data/audit")
PEOPLE = ("archit", "harsha")
N_SHARED, N_EACH, SEED = 30, 35, 2026
SHOWN = ["text_sha1", "pre_decision_text", "post_decision_text"]
TO_FILL = ["outcome_true", "reason_true", "split_ok", "notes"]


def excel_safe(text):
    """Add a leading space so a spreadsheet does not read the text as a formula."""
    return " " + text if text[:1] in ("=", "+", "-", "@") else text


def make_sheets(sample):
    need = N_SHARED + N_EACH * len(PEOPLE)
    if len(sample) != need or sample["text_sha1"].duplicated().any():
        raise ValueError(f"expected {need} rows with unique text_sha1, got {len(sample)}")
    mixed = sample.sample(frac=1, random_state=SEED).reset_index(drop=True)
    sheets = {}
    for k, person in enumerate(PEOPLE):
        start = N_SHARED + k * N_EACH
        part = pd.concat([mixed[:N_SHARED], mixed[start:start + N_EACH]], ignore_index=True)[SHOWN]
        for col in ("pre_decision_text", "post_decision_text"):
            part[col] = part[col].map(excel_safe)
        part.insert(0, "row", range(1, len(part) + 1))
        for col in TO_FILL:
            part[col] = ""
        sheets[person] = part
    return sheets


def main():
    paths = {p: OUT / f"labels_{p}.csv" for p in PEOPLE}
    existing = [str(p) for p in paths.values() if p.exists()]
    if existing:
        sys.exit(f"Stopped: already exists, not overwriting: {', '.join(existing)}")
    sheets = make_sheets(pd.read_csv(SAMPLE, keep_default_na=False, dtype=str))
    OUT.mkdir(parents=True, exist_ok=True)
    for person, path in paths.items():
        sheets[person].to_csv(path, index=False, encoding="utf-8-sig")
        print(f"{path}: {len(sheets[person])} awards")


if __name__ == "__main__":
    main()
