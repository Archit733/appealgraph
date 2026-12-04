"""
Phase 2 audit report: how well the parser and the local AI label awards, measured against the hand labels.

Usage (from the repo root):
    python3 scripts/audit_report.py

Reads data/audit/label30_*.csv (shared, both people), data/audit/label35_*.csv (one person each),
data/audit/ai_labels.csv and data/audit_sample.csv. Prints counts only, never award text or notes.

- Kappa: agreement between the two people on the shared 30 (all years).
- Accuracy with Wilson 95% intervals: development years only (2004-2012). Test years 2013-14 and 2016-17 are left out.
- UNKNOWN / UNCLEAR answers are counted separately, not scored as right or wrong.
"""

import math
from pathlib import Path

import pandas as pd

AUDIT = Path("data/audit")
SAMPLE = Path("data/audit_sample.csv")
PEOPLE = ("archit", "harsha")
FIELDS = ("outcome_true", "reason_true", "split_ok")
NO_ANSWER = {"", "UNKNOWN", "UNCLEAR"}
DEV_YEARS = (2004, 2012)


def cohen_kappa(labels_a, labels_b):
    a, b = list(labels_a), list(labels_b)
    if len(a) != len(b) or not a:
        raise ValueError("need two label lists of the same, non-zero length")
    n = len(a)
    observed = sum(x == y for x, y in zip(a, b)) / n
    expected = sum((a.count(c) / n) * (b.count(c) / n) for c in set(a) | set(b))
    if expected == 1:
        return float("nan")  # both people used one single label: agreement by chance is total, kappa undefined
    return (observed - expected) / (1 - expected)


def accuracy(true, predicted):
    t, p = list(true), list(predicted)
    if len(t) != len(p) or not t:
        raise ValueError("need two label lists of the same, non-zero length")
    return sum(x == y for x, y in zip(t, p)) / len(t)


def wilson_interval(correct, total, z=1.96):
    if total <= 0 or not 0 <= correct <= total:
        raise ValueError("need 0 <= correct <= total and total > 0")
    phat = correct / total
    centre = (phat + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(phat * (1 - phat) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    low = 0.0 if correct == 0 else max(0.0, centre - half)
    high = 1.0 if correct == total else min(1.0, centre + half)
    return low, high


def development_rows(table):
    year = pd.to_numeric(table["period_year"], errors="coerce")
    return table[year.between(*DEV_YEARS)]


# ----------------------------------------------------------------- loading
def read(path):
    d = pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    for c in FIELDS:
        d[c] = d[c].str.strip().str.upper()
    return d


def filled(d):
    return d[list(FIELDS)].ne("").any(axis=1)


def human_labels():
    """One hand label per award, plus where it came from. Shared awards need both people to agree, or a final file."""
    rows, shared = [], {p: read(AUDIT / f"label30_{p}.csv") for p in PEOPLE}
    final = AUDIT / "label30_final.csv"
    if final.exists():
        rows.append(read(final).assign(source="shared: final"))
    elif all(filled(d).all() for d in shared.values()):
        a, b = (shared[p].set_index("text_sha1")[list(FIELDS)] for p in PEOPLE)
        agree = a.where(a.eq(b), "")  # keep a label only where both people chose it
        rows.append(agree.reset_index().assign(source="shared: both agree"))
    else:
        rows.append(shared["archit"].assign(source="shared: archit only (provisional)"))
    for p in PEOPLE:
        d = read(AUDIT / f"label35_{p}.csv")
        rows.append(d[filled(d)].assign(source=f"own 35: {p}"))
    out = pd.concat(rows, ignore_index=True)[["text_sha1", *FIELDS, "source"]]
    return out.drop_duplicates("text_sha1")


# ----------------------------------------------------------------- report
def score(name, truth, guess):
    usable = truth.ne("") & ~guess.isin(NO_ANSWER)
    n, k = int(usable.sum()), int((truth[usable] == guess[usable]).sum())
    no_answer = int((truth.ne("") & guess.isin(NO_ANSWER)).sum())
    if n == 0:
        print(f"  {name}: nothing to score")
        return
    low, high = wilson_interval(k, n)
    print(f"  {name}: {k}/{n} = {k / n:.0%} (95% range {low:.0%}-{high:.0%}); gave no answer on {no_answer}")


def confusion(name, truth, guess):
    keep = truth.ne("")
    table = pd.crosstab(truth[keep].rename("hand label"), guess[keep].rename(name))
    print(f"\n  {name} (rows = hand label, columns = {name}):\n" + table.to_string())


def main():
    shared = {p: read(AUDIT / f"label30_{p}.csv") for p in PEOPLE}
    print("1. Agreement between the two people on the shared 30 (kappa; 0.7 or more is the target)")
    if all(filled(d).all() for d in shared.values()):
        a, b = (shared[p].set_index("text_sha1").loc[shared["archit"]["text_sha1"]] for p in PEOPLE)
        for c in FIELDS:
            both = a[c].ne("") & b[c].ne("")
            k = cohen_kappa(a[c][both], b[c][both])
            print(f"  {c}: kappa {k:.2f} on {int(both.sum())} awards; same label on {int((a[c][both] == b[c][both]).sum())}")
    else:
        print("  waiting: " + ", ".join(f"{p} has {int(filled(d).sum())}/30" for p, d in shared.items()))

    sample = pd.read_csv(SAMPLE, dtype=str, keep_default_na=False)
    ai = pd.read_csv(AUDIT / "ai_labels.csv", dtype=str, keep_default_na=False)
    labels = human_labels()
    d = labels.merge(sample[["text_sha1", "period_year", "split_method", "outcome_guess", "reason_guess"]], on="text_sha1").merge(ai, on="text_sha1", how="left").fillna("")
    dev = development_rows(d)
    print(f"\nHand-labelled awards: {len(d)} ({d['source'].value_counts().to_dict()})")
    print(f"Scored below: {len(dev)} from 2004-2012. Left out: {len(d) - len(dev)} from test years or with no year.")

    print("\n2. Accuracy against the hand labels (2004-2012 only)")
    for truth, guesses in (("outcome_true", ("outcome_guess", "outcome_ai")), ("reason_true", ("reason_guess", "reason_ai"))):
        for g in guesses:
            score(f"{g} vs {truth}", dev[truth], dev[g])

    print("\n3. Facts/decision split (target: 98% of split awards marked Y)")
    split = dev[~dev["split_method"].str.startswith("none")]
    ok = split["split_ok"].isin(["Y", "N"])
    k, n = int(split["split_ok"].eq("Y").sum()), int(ok.sum())
    if n:
        low, high = wilson_interval(k, n)
        print(f"  ruling hidden in {k}/{n} = {k / n:.0%} (95% range {low:.0%}-{high:.0%}); split_ok = N on {n - k}")
    print(f"  awards never split: {int((~dev['split_method'].str.startswith('none')).eq(False).sum())} (left out of training)")

    print("\n4. Confusion tables (2004-2012 only)")
    for truth, g in (("outcome_true", "outcome_guess"), ("outcome_true", "outcome_ai"), ("reason_true", "reason_guess"), ("reason_true", "reason_ai")):
        confusion(g, dev[truth], dev[g])


if __name__ == "__main__":
    main()
