"""
The money tool (Phase 6): roughly how much money is at stake in a rejected claim.

    expected payout = chance the patient wins x the claim's disputed amount x typical share paid when patients won

Rules (pinned by tests/test_human_money.py, written by Archit first):
- Typical share: the median of awarded / disputed over earlier awards only (dated strictly before the claim) that the
  patient won (allowed or partly allowed), that have both amounts (each above 0), and that the amount extractor did
  not flag for review. Awards without a date never count. One share for all reasons: too few awards have amounts to split by reason.
- Fewer than min_n such awards: no share and no payout, with a note saying so.
- The claim's disputed amount is optional. When given, it must be a number above 0; otherwise ValueError.
- Claims dated in the test years are refused unless allow_test=True (same lock as the other tools).
- The output is numbers, a note and a warning only: no award IDs and no award text.
- It is information only. It never changes the recommendation rules in assistant.py.
- Shares are ratios of amounts from the same award, so old rupees need no inflation adjustment.
- load_money_history refuses a finance file built from a different awards dataset: given awards_md5, the finance
  file's source_dataset_md5 must be present and match it (from Harsha's review).
"""

import importlib.util
import math
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
WINS = ("ALLOWED", "PARTLY_ALLOWED")
MIN_N = 10
FINANCE_COLUMNS = ["award_id", "awarded_inr", "disputed_inr", "review_required"]
VERSION_COLUMN = "source_dataset_md5"
AWARD_COLUMNS = ["award_id", "award_date", "outcome_true", "reason_true"]


def _load(name):
    spec = importlib.util.spec_from_file_location(f"appealgraph_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tools = _load("tools")


def _flagged(value):
    """True if the extractor flagged the award for review. The text "False" means not flagged; anything unknown
    counts as flagged, so an award is only used when we are sure it was not flagged."""
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    return str(value).strip().lower() not in ("false", "0", "no")


def _disputed(claim):
    """The claim's disputed amount as a number, or None when it was not given."""
    raw = claim.get("disputed_inr")
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if isinstance(raw, bool):
        raise ValueError("disputed_inr must be an amount in rupees, above 0")
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"disputed_inr must be an amount in rupees, above 0; got {raw!r}") from None
    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"disputed_inr must be an amount in rupees, above 0; got {raw!r}")
    return value


def earlier_shares(history, claim_date):
    """awarded / disputed for each usable award dated strictly before the claim (see the rules above)."""
    if history is None or history.empty:
        return pd.Series(dtype=float)
    dates = pd.to_datetime(history["award_date"], errors="coerce", format="%Y-%m-%d")
    awarded = pd.to_numeric(history["awarded_inr"], errors="coerce")
    disputed = pd.to_numeric(history["disputed_inr"], errors="coerce")
    won = history["outcome_true"].astype(str).str.strip().str.upper().isin(WINS)
    flagged = history["review_required"].map(_flagged).astype(bool)
    keep = (dates < pd.Timestamp(claim_date)) & won & (awarded > 0) & (disputed > 0) & ~flagged
    return awarded[keep] / disputed[keep]


def money_at_stake(claim, history, predict, min_n=MIN_N, allow_test=False):
    claim_date = tools._check_date(claim, allow_test)
    disputed = _disputed(claim)
    odds = tools.outcome_chance(claim, predict)
    shares = earlier_shares(history, claim_date)
    n = len(shares)
    typical = float(shares.median()) if n >= min_n else None

    notes = []
    if typical is None:
        notes.append(f"not enough earlier awards with both amounts to estimate a typical share ({n}; need {min_n})")
    if disputed is None:
        notes.append("no disputed amount was given, so no payout is worked out")

    def payout(chance):
        return None if typical is None or disputed is None else round(chance * disputed * typical)

    return {"disputed_inr": disputed, "chance": odds["chance"], "low": payout(odds["low"]),
            "high": payout(odds["high"]), "typical_recovery": typical, "n_earlier": n,
            "expected_payout": payout(odds["chance"]), "note": "; ".join(notes),
            "warning": "Rough estimate only. The chance is weak evidence (see outcome_chance), and the typical share "
                       f"comes from {n} earlier awards whose amounts could be read. Legal and handling costs are not "
                       "subtracted, and any interest the Ombudsman adds is not included. Information only: it does "
                       "not decide the recommendation."}


def load_money_history(awards, finance, awards_md5=None):
    """Join the awards (date, outcome, reason) with the finance amounts on award_id. Awards with no finance row are
    dropped. Amounts become numbers; review_required becomes True/False (unknown counts as flagged).
    awards_md5: the md5 of the awards file; the finance file must say it was built from exactly that file."""
    table = finance if isinstance(finance, pd.DataFrame) else pd.read_csv(finance, dtype=str, keep_default_na=False)
    if awards_md5 is not None:
        built_from = set(table[VERSION_COLUMN].astype(str).str.strip()) if VERSION_COLUMN in table else set()
        if built_from != {awards_md5}:
            raise ValueError(f"the finance file was built from awards dataset {sorted(built_from) or 'unknown'}, but "
                             f"the current one is {awards_md5}: rebuild the finance file from the current dataset")
    joined = awards[[c for c in AWARD_COLUMNS if c in awards]].merge(table[FINANCE_COLUMNS], on="award_id",
                                                                       how="inner", validate="one_to_one")
    for column in ("awarded_inr", "disputed_inr"):
        joined[column] = pd.to_numeric(joined[column], errors="coerce")
    joined["review_required"] = joined["review_required"].map(_flagged).astype(bool)
    return joined
