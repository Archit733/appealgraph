"""
Dataset v2: one outcome and one reason per award, with where each came from.

Usage (from the repo root):
    python3 scripts/build_dataset_v2.py   # data/awards_v3.csv + data/audit/* -> data/awards_v4.csv (never overwrites)

Rules (pinned by tests/test_human_dataset_v2.py, written by Archit first):
- Each label is chosen separately for outcome and reason: shared final answer ("final"), else a person's label ("hand"),
  else local-AI label ("ai"), else parser guess ("parser"), else blank ("none").
- Blank, UNKNOWN and UNCLEAR are "no answer" and fall through to the next source.
- Two people giving different outcomes or reasons with no final answer stops the build (ValueError), never a silent pick.
- Two different AI answers for one award stop the build, unless a final or hand label settles that field.
- Any label outside the agreed codes, or any label whose text_sha1 matches no award, stops the build.
- split_ok: a final answer wins; otherwise any person's N makes it N.
- target: ALLOWED / PARTLY_ALLOWED -> 1, DISMISSED -> 0, anything else -> blank (not used for outcome training).
- text_ok: split at a heading, outcome not from the AI, a person marked split_ok = Y, and no ruling words in the facts
  (leakage_checks.verdict_hits). Only these awards may feed text models.
- Every label file must have text_sha1, outcome_true, reason_true and split_ok; a missing or misnamed column stops the build.
- year_estimated: the award has a year but no award date, so the year was worked out, not read.
Prints counts only, never award text.
"""

import importlib.util
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
AUDIT = Path("data/audit")
DATA, OUT = Path("data/awards_v3.csv"), Path("data/awards_v4.csv")

OUTCOMES = {"ALLOWED", "PARTLY_ALLOWED", "DISMISSED", "REMANDED", "CLOSED_NO_AWARD", "NON_ENTERTAINABLE"}
REASONS = {"PED", "WAIT", "HOSP", "DOCS", "RNC", "ROOM", "NONPAY", "MISREP", "EXCL", "COVERAGE", "OTHER"}
SPLIT = {"Y", "N"}
NO_ANSWER = {"", "UNKNOWN", "UNCLEAR"}
WIN, LOSS = {"ALLOWED", "PARTLY_ALLOWED"}, {"DISMISSED"}

_spec = importlib.util.spec_from_file_location("leakage_checks", HERE / "leakage_checks.py")
_lc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_lc)
group_of_year = _lc.group_of_year


LABEL_COLUMNS = ("text_sha1", "outcome_true", "reason_true", "split_ok")


def check_label_columns(table, name):
    """Stop if a label file lacks a required column (for example 'split ok' typed with a space)."""
    missing = [c for c in LABEL_COLUMNS if c not in table.columns]
    if missing:
        raise ValueError(f"{name}: missing column(s) {missing}; found {list(table.columns)}")


def _clean(table, columns, allowed, where):
    """Strip and upper-case label columns; stop on any code outside the agreed list."""
    table = table.copy()
    for col, ok in zip(columns, allowed):
        table[col] = table[col].fillna("").astype(str).str.strip().str.upper()
        bad = sorted(set(table[col]) - ok - NO_ANSWER)
        if bad:
            raise ValueError(f"unknown label in {where} column {col}: {bad}")
        table[col] = table[col].where(~table[col].isin(NO_ANSWER), "")
    return table


def _one_value(values, sha, field, who):
    """The single answer given for one field, or "" if none. Two different answers stop the build."""
    given = sorted({v for v in values if v})
    if len(given) > 1:
        fix = "add a final answer" if who == "hand" else "add a hand label to settle it"
        raise ValueError(f"{who} labels conflict for {sha} on {field}: {given}; {fix}")
    return given[0] if given else ""


def _check_matched(table, award_shas, name):
    orphans = sorted(set(table["text_sha1"]) - award_shas)
    if orphans:
        raise ValueError(f"{name}: {len(orphans)} labels match no award (unmatched text_sha1), e.g. {orphans[:3]}")


def build_dataset_v2(awards, hand_labels, ai_labels, final_labels=None):
    if awards["text_sha1"].duplicated().any():
        raise ValueError("awards must have one row per text_sha1")
    fields = ["outcome_true", "reason_true", "split_ok"]
    check_label_columns(hand_labels, "hand labels")
    if final_labels is not None:
        check_label_columns(final_labels, "final labels")
    hand = _clean(hand_labels, fields, [OUTCOMES, REASONS, SPLIT], "hand labels")
    ai = _clean(ai_labels, ["outcome_ai", "reason_ai"], [OUTCOMES, REASONS], "AI labels")
    final = _clean(final_labels if final_labels is not None else pd.DataFrame(columns=["text_sha1", *fields]),
                   fields, [OUTCOMES, REASONS, SPLIT], "final labels")
    parser = _clean(awards[["text_sha1", "outcome_guess", "reason_guess"]], ["outcome_guess", "reason_guess"],
                    [OUTCOMES, REASONS], "parser guesses")

    award_shas = set(awards["text_sha1"])
    for name, table in (("hand labels", hand), ("AI labels", ai), ("final labels", final)):
        _check_matched(table, award_shas, name)
    if final["text_sha1"].duplicated().any():
        raise ValueError("final labels must have one row per text_sha1")
    hand_by = {sha: g for sha, g in hand.groupby("text_sha1")}
    ai_by = {sha: g for sha, g in ai.groupby("text_sha1")}
    final_by = final.set_index("text_sha1")

    rows = []
    for sha, guess_outcome, guess_reason in parser.itertuples(index=False):
        h, a = hand_by.get(sha), ai_by.get(sha)
        f = final_by.loc[sha] if sha in final_by.index else None
        row = {}
        h_split = set(h["split_ok"]) if h is not None else set()
        row["split_ok"] = (f["split_ok"] if f is not None and f["split_ok"]
                           else "N" if "N" in h_split else "Y" if "Y" in h_split else "")
        for name, field, ai_col, guess in (("outcome", "outcome_true", "outcome_ai", guess_outcome),
                                           ("reason", "reason_true", "reason_ai", guess_reason)):
            final_value = f[field] if f is not None else ""
            hand_value = "" if final_value or h is None else _one_value(h[field], sha, field, "hand")
            ai_value = "" if final_value or hand_value or a is None else _one_value(a[ai_col], sha, ai_col, "AI")
            for value, source in ((final_value, "final"), (hand_value, "hand"), (ai_value, "ai"), (guess, "parser"), ("", "none")):
                if value or source == "none":
                    row[f"{name}_true"], row[f"{name}_source"] = value, source
                    break
        rows.append(row)

    out = awards.reset_index(drop=True).copy()
    labels = pd.DataFrame(rows, columns=["outcome_true", "outcome_source", "reason_true", "reason_source", "split_ok"])
    for col in labels.columns:
        out[col] = labels[col].to_numpy()
    out["target"] = pd.Series([1 if o in WIN else 0 if o in LOSS else "" for o in out["outcome_true"]], dtype=object)
    out["group"] = out["period_year"].map(group_of_year)
    year = out["period_year"].fillna("").astype(str).str.strip()
    date = out["award_date"].fillna("").astype(str).str.strip() if "award_date" in out else pd.Series("", index=out.index)
    out["year_estimated"] = year.ne("") & date.eq("")
    no_ruling_words = (~out["pre_decision_text"].fillna("").astype(str).map(lambda t: bool(_lc.verdict_hits(t)))
                       if "pre_decision_text" in out else pd.Series(True, index=out.index))
    out["text_ok"] = (out["split_method"].astype(str).str.startswith("header")
                      & out["outcome_source"].ne("ai") & out["split_ok"].eq("Y") & no_ruling_words)
    return out


# ----------------------------------------------------------------- real files
def _read(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def load_hand_labels():
    files = {"label30_archit.csv": "archit", "label30_harsha.csv": "harsha", "label35_archit.csv": "archit",
             "label35_harsha.csv": "harsha", "eval_unknown_archit.csv": "archit", "eval_unknown_harsha.csv": "harsha",
             "check50_archit.csv": "archit"}
    parts = []
    for name, person in files.items():
        d = _read(AUDIT / name)
        check_label_columns(d, name)
        parts.append(d[["text_sha1", "outcome_true", "reason_true", "split_ok"]].assign(annotator=person, file=name))
    return pd.concat(parts, ignore_index=True)


def main():
    if OUT.exists():
        sys.exit(f"Stopped: {OUT} already exists, not overwriting")
    awards = _read(DATA)
    awards = awards[awards["is_health"].eq("True")].reset_index(drop=True)
    ai = pd.concat([_read(AUDIT / "ai_labels.csv"), _read(AUDIT / "ai_labels_train_unknown.csv")], ignore_index=True)
    ai = ai[["text_sha1", "outcome_ai", "reason_ai"]]
    print(f"AI labelled {int(ai['text_sha1'].duplicated().sum())} awards twice (a clash stops the build unless a hand label settles it)")
    out = build_dataset_v2(awards, load_hand_labels(), ai, _read(AUDIT / "label30_final.csv"))
    out.to_csv(OUT, index=False)
    print(f"{OUT}: {len(out)} health awards")
    print("outcome source:", out["outcome_source"].value_counts().to_dict())
    print("reason source:", out["reason_source"].value_counts().to_dict())
    print("target by group:", out.groupby("group")["target"].apply(lambda s: s.astype(str).value_counts().to_dict()).to_dict())
    print("text_ok by group:", out[out["text_ok"]]["group"].value_counts().to_dict())


if __name__ == "__main__":
    main()
