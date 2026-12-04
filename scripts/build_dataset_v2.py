"""
Dataset v2: one outcome and one reason per award, with where each came from.

Usage (from the repo root):
    python3 scripts/build_dataset_v2.py   # data/awards_v3.csv + data/audit/* -> data/awards_v4.csv (never overwrites)

Rules (pinned by tests/test_human_dataset_v2.py, written by Archit first):
- Each label is chosen separately for outcome and reason: hand label, else local-AI label, else parser guess, else blank ("none").
- Blank, UNKNOWN and UNCLEAR are "no answer" and fall through to the next source.
- A shared final answer (label30_final.csv) wins over the two people's own labels.
- Two people giving different outcomes or reasons with no final answer stops the build (ValueError), never a silent pick.
- Any label outside the agreed codes stops the build.
- split_ok: a final answer wins; otherwise any person's N makes it N.
- target: ALLOWED / PARTLY_ALLOWED -> 1, DISMISSED -> 0, anything else -> blank (not used for outcome training).
- text_ok: split at a heading, outcome not from the AI, and split_ok not N. Only these awards may feed text models.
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


def _one_hand_value(values, sha, field):
    given = sorted({v for v in values if v})
    if len(given) > 1:
        raise ValueError(f"hand labels conflict for {sha} on {field}: {given}; add a final answer")
    return given[0] if given else ""


def build_dataset_v2(awards, hand_labels, ai_labels, final_labels=None):
    if awards["text_sha1"].duplicated().any():
        raise ValueError("awards must have one row per text_sha1")
    fields = ["outcome_true", "reason_true", "split_ok"]
    hand = _clean(hand_labels, fields, [OUTCOMES, REASONS, SPLIT], "hand labels")
    ai = _clean(ai_labels, ["outcome_ai", "reason_ai"], [OUTCOMES, REASONS], "AI labels")
    final = _clean(final_labels if final_labels is not None else pd.DataFrame(columns=["text_sha1", *fields]),
                   fields, [OUTCOMES, REASONS, SPLIT], "final labels")
    parser = _clean(awards[["text_sha1", "outcome_guess", "reason_guess"]], ["outcome_guess", "reason_guess"],
                    [OUTCOMES, REASONS], "parser guesses")

    for name, table in (("AI labels", ai), ("final labels", final)):
        if table["text_sha1"].duplicated().any():
            raise ValueError(f"{name} must have one row per text_sha1")
    hand_by = {sha: g for sha, g in hand.groupby("text_sha1")}
    ai_by = ai.set_index("text_sha1")
    final_by = final.set_index("text_sha1")

    rows = []
    for sha, guess_outcome, guess_reason in parser.itertuples(index=False):
        h = hand_by.get(sha)
        f = final_by.loc[sha] if sha in final_by.index else None
        person = {}
        for field in fields:
            if f is not None and f[field]:
                person[field] = f[field]
            elif h is None:
                person[field] = ""
            elif field == "split_ok":
                marks = set(h[field])
                person[field] = "N" if "N" in marks else "Y" if "Y" in marks else ""
            else:
                person[field] = _one_hand_value(h[field], sha, field)
        a = ai_by.loc[sha] if sha in ai_by.index else None
        row = {"split_ok": person["split_ok"]}
        for name, hand_value, ai_col, guess in (("outcome", person["outcome_true"], "outcome_ai", guess_outcome),
                                                ("reason", person["reason_true"], "reason_ai", guess_reason)):
            ai_value = a[ai_col] if a is not None else ""
            for value, source in ((hand_value, "hand"), (ai_value, "ai"), (guess, "parser"), ("", "none")):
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
    out["text_ok"] = (out["split_method"].astype(str).str.startswith("header")
                      & out["outcome_source"].ne("ai") & out["split_ok"].ne("N"))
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
        if "split_ok" not in d:
            d["split_ok"] = ""
        parts.append(d[["text_sha1", "outcome_true", "reason_true", "split_ok"]].assign(annotator=person, file=name))
    return pd.concat(parts, ignore_index=True)


def main():
    if OUT.exists():
        sys.exit(f"Stopped: {OUT} already exists, not overwriting")
    awards = _read(DATA)
    awards = awards[awards["is_health"].eq("True")].reset_index(drop=True)
    ai = pd.concat([_read(AUDIT / "ai_labels.csv"), _read(AUDIT / "ai_labels_train_unknown.csv")], ignore_index=True)
    ai = ai[["text_sha1", "outcome_ai", "reason_ai"]]
    twice = int(ai["text_sha1"].duplicated().sum())
    ai = ai.drop_duplicates("text_sha1", keep="first")  # labelled twice: keep the audit-file answer (all such awards have hand labels)
    print(f"AI labelled {twice} awards twice; kept the first audit-file answer")
    out = build_dataset_v2(awards, load_hand_labels(), ai, _read(AUDIT / "label30_final.csv"))
    out.to_csv(OUT, index=False)
    print(f"{OUT}: {len(out)} health awards")
    print("outcome source:", out["outcome_source"].value_counts().to_dict())
    print("reason source:", out["reason_source"].value_counts().to_dict())
    print("target by group:", out.groupby("group")["target"].apply(lambda s: s.astype(str).value_counts().to_dict()).to_dict())
    print("text_ok by group:", out[out["text_ok"]]["group"].value_counts().to_dict())


if __name__ == "__main__":
    main()
