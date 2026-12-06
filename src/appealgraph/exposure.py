"""
Expected exposure for a rejected claim (Phase 6, Harsha's E = P x D x R - C).

    expected payout   = P x D x R
    expected exposure = P x D x R - C

P: the calibrated chance the patient wins (0 to 1), from the Phase 3 model.
D: the disputed amount. The claim's own amount when the extractor found one and did not flag it ("real"). Otherwise an
   estimate: the median disputed amount of the claim's 5 most similar EARLIER awards (graph search) that have one, used
   only when at least `min_known` of them do ("estimated"). With fewer, D is missing and no exposure is given.
   The median, not the mean, because one large bill would swamp a mean of five.
R: the recovery rate for the claim's reason class (PED, WAIT, HOSP, ...): the median of awarded / disputed over won
   awards of that class in the training years only. A class with fewer than `min_class` such awards uses the median
   over all classes instead (recorded as "pooled").
C: Harsha's fixed cost of contesting for the reason class (COST_BY_REASON); OTHER for anything not listed.
   C is the insurer's cost of contesting, not money paid to the patient, so errors against the awarded amount are
   measured on P x D x R, never on E.

DRAFT, written by an AI agent (see AI_USAGE.md). Per CLAUDE.md, a human-written test must pin these rules
(tests/test_human_exposure.py) before any number from this module is reported.
"""

import numpy as np
import pandas as pd

WINS = ("ALLOWED", "PARTLY_ALLOWED")
COST_BY_REASON = {"PED": 1000, "WAIT": 600, "HOSP": 900, "NONPAY": 400, "ROOM": 400, "RNC": 700, "DOCS": 300,
                  "MISREP": 1200, "EXCL": 600, "OTHER": 500}
MIN_KNOWN = 2
MIN_CLASS = 5


def _reason(value):
    r = str(value or "").strip().upper()
    return r if r in COST_BY_REASON else "OTHER"


def cost(reason):
    return COST_BY_REASON[_reason(reason)]


def _usable(history):
    """Rows whose amounts can be trusted: not flagged for review."""
    flagged = history["review_required"].astype(str).str.strip().str.lower().isin(("true", "1", "yes"))
    return history[~flagged]


def recovery_rates(train_history, min_class=MIN_CLASS):
    """{reason: (rate, n, how)} from won training-year awards with both amounts above 0, plus a pooled rate."""
    h = _usable(train_history)
    awarded = pd.to_numeric(h["awarded_inr"], errors="coerce")
    disputed = pd.to_numeric(h["disputed_inr"], errors="coerce")
    won = h["outcome_true"].astype(str).str.strip().str.upper().isin(WINS)
    keep = won & (awarded > 0) & (disputed > 0)
    share = (awarded[keep] / disputed[keep]).clip(upper=1.5)  # guard against a misread amount; real shares sit near 0-1
    reasons = h.loc[keep, "reason_true"].map(_reason)
    pooled = float(share.median()) if len(share) else None
    rates = {"_pooled": (pooled, int(len(share)), "pooled")}
    for r in COST_BY_REASON:
        s = share[reasons == r]
        rates[r] = (float(s.median()), int(len(s)), "class") if len(s) >= min_class else (pooled, int(len(s)), "pooled")
    return rates


def disputed_amount(award_id, own, neighbours, amounts, min_known=MIN_KNOWN):
    """(D, source, n_used). own: this award's usable disputed amount or NaN. neighbours: award_ids of its similar
    earlier awards. amounts: award_id -> usable disputed amount (NaN when unknown)."""
    if pd.notna(own) and own > 0:
        return float(own), "real", 1
    known = [amounts.get(a) for a in neighbours]
    known = [v for v in known if v is not None and pd.notna(v) and v > 0]
    if len(known) >= min_known:
        return float(np.median(known)), "estimated", len(known)
    return None, "missing", len(known)


def exposure(p, d, r, c):
    """(expected payout P x D x R, expected exposure P x D x R - C); None when D or R is missing."""
    if d is None or r is None:
        return None, None
    payout = p * d * r
    return payout, payout - c
