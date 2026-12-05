"""
Model inputs for Phase 3. Only facts known before the Ombudsman decided, from an approved list.

Rules (pinned by tests/test_human_phase3.py, written by Archit first):
- check_allowed: any column outside ALLOWED stops the program. Text, outcomes and amounts are never inputs.
- build_features: exactly the ALLOWED columns, in that order; blank categories become "UNKNOWN".
- insurer_past_win_rate: (wins + 1) / (decided + 2) over the same insurer's strictly earlier wins and losses.
  An award with no date is counted only from the following year, and itself sees only earlier years.
- features_for_claim: a new claim's inputs, built by the same code as training (pinned by tests/test_human_monitor.py).
- split_train_by_year: early / late training rows, for a practice exam inside 2004-10. Refuses non-train rows.
- rows_for: one year group with a win/loss target. Validation and test leave out guessed years.
  Test groups are locked unless allow_test=True.
"""

import pandas as pd

ALLOWED = ("insurer", "office", "period_year", "policy_category", "reason_true", "insurer_past_win_rate")
CATEGORIES = ("insurer", "office", "policy_category", "reason_true")
GROUPS = ("train", "val", "test", "shifted")
LOCKED = ("test", "shifted")


def check_allowed(columns):
    bad = [c for c in columns if c not in ALLOWED]
    if bad:
        raise ValueError(f"model inputs not allowed: {bad}; approved inputs are {list(ALLOWED)}. "
                         "Text, outcomes, amounts and anything taken from the Ombudsman's ruling are never inputs.")


def _target(values):
    """1 / 0 for a win / loss (int or text), None for anything else."""
    out = []
    for v in values:
        s = str(v).strip()
        out.append(1 if s in ("1", "1.0") else 0 if s in ("0", "0.0") else None)
    return out


def _is_true(values):
    return pd.Series([str(v).strip().lower() == "true" for v in values], index=values.index)


def insurer_past_win_rate(awards):
    """For each award, the smoothed win rate of the same insurer's strictly earlier decided awards."""
    date = pd.to_datetime(awards["award_date"].fillna("").astype(str).str.strip(), errors="coerce", format="%Y-%m-%d")
    year = pd.to_numeric(awards["period_year"], errors="coerce")
    jan1 = pd.to_datetime(year.astype("Int64").astype(str) + "-01-01", errors="coerce")
    dec31 = pd.to_datetime(year.astype("Int64").astype(str) + "-12-31", errors="coerce")
    cutoff = date.fillna(jan1)      # what this award may see: strictly before its date (or before its year if undated)
    available = date.fillna(dec31)  # when this award becomes known: its date (or the end of its year if undated)
    target = _target(awards["target"])
    insurer = awards["insurer"].fillna("").astype(str).str.strip().replace("", "UNKNOWN")

    rates = pd.Series(0.5, index=awards.index, dtype=float)
    for _, idx in insurer.groupby(insurer).groups.items():
        known = [(available[j], target[awards.index.get_loc(j)]) for j in idx]
        known = [(a, t) for a, t in known if t is not None and pd.notna(a)]
        for i in idx:
            c = cutoff[i]
            if pd.isna(c):
                continue
            seen = [t for a, t in known if a < c]
            rates[i] = (sum(seen) + 1) / (len(seen) + 2)
    return rates


def build_features(awards):
    out = pd.DataFrame(index=awards.index)
    for col in ALLOWED:
        if col == "insurer_past_win_rate":
            out[col] = insurer_past_win_rate(awards)
        elif col == "period_year":
            out[col] = pd.to_numeric(awards[col], errors="coerce")
        else:
            out[col] = awards[col].fillna("").astype(str).str.strip().replace("", "UNKNOWN")
    check_allowed(out.columns)
    return out


def features_for_claim(claim, awards):
    """The model inputs for a new claim, built exactly as for training (no training-serving skew): the claim is added
    as one more row and goes through build_features, so its insurer past win rate uses only earlier awards."""
    row = {"award_id": "CLAIM", "insurer": claim.get("insurer", ""), "office": claim.get("office", ""),
           "period_year": int(str(claim["claim_date"])[:4]), "policy_category": claim.get("policy_category", ""),
           "reason_true": claim.get("reason", ""), "award_date": claim["claim_date"], "target": ""}
    both = pd.concat([awards, pd.DataFrame([row])], ignore_index=True)
    return build_features(both).iloc[-1]


def split_train_by_year(rows, last_early_year):
    """Split training rows into early (year <= last_early_year) and late (after it), for a practice exam inside 2004-10."""
    if not rows["group"].eq("train").all():
        raise ValueError("split_train_by_year only splits train rows (2004-10)")
    year = pd.to_numeric(rows["period_year"], errors="coerce")
    return rows[year <= last_early_year], rows[year > last_early_year]


def rows_for(awards, part, allow_test=False):
    if part not in GROUPS:
        raise ValueError(f"unknown part {part!r}; use one of {GROUPS}")
    if part in LOCKED and not allow_test:
        raise ValueError(f"the {part} set is locked (test years); pass allow_test=True only for the one logged final run")
    keep = awards["group"].eq(part) & pd.Series([t is not None for t in _target(awards["target"])], index=awards.index)
    if part != "train":
        keep &= ~_is_true(awards["year_estimated"])
    return awards[keep]
