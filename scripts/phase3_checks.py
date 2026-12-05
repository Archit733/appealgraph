"""
Phase 3 checks on the front-runner (logistic regression), practice years only. The test years are never used.

Usage (from the repo root):
    python3 scripts/phase3_checks.py

1. Without AI labels: train without the awards whose outcome came from the local AI.
   Both versions are scored on the same awards (labels from people or the parser only).
2. Reasons from the facts only: hand reasons were chosen by people who saw the ruling.
   Replace them with the parser's reason, which reads the facts part only.
3. Honest chances: group the predictions into five bands and compare the average predicted chance with the real win rate.
Prints numbers only, never award text.
"""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("train_baselines", HERE / "train_baselines.py")
tb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tb)
f, e = tb.f, tb.e
COLS = tb.CATS + tb.NUMS
N_BOOT, SEED = tb.N_BOOT, tb.SEED


def lr_scores(X, rows_train, rows_score):
    f.check_allowed(COLS)
    y_train = rows_train["target"].astype(int).to_numpy()
    model = tb.logistic(tb.CATS, tb.NUMS).fit(X.loc[rows_train.index, COLS], y_train)
    return model.predict_proba(X.loc[rows_score.index, COLS])[:, 1]


def within_with_range(rows_score, p, X):
    y = rows_score["target"].astype(int).to_numpy()
    both = np.column_stack([p, pd.factorize(X.loc[rows_score.index, "office"])[0]])
    w = tb.within(y, both)
    lo, hi = e.bootstrap_interval(y, both, tb.within, n=N_BOOT, seed=SEED)
    return f"{w:.3f} [{lo:.3f}, {hi:.3f}]"


def exams(awards):
    train, val = f.rows_for(awards, "train"), f.rows_for(awards, "val")
    early, late = f.split_train_by_year(train, 2008)
    return {"exam 1 (2004-08 -> 2009-10)": (early, late), "exam 2 (2004-10 -> 2011-12)": (train, val)}


def main():
    awards = pd.read_csv(tb.DATA, dtype=str, keep_default_na=False)
    X = f.build_features(awards)
    not_ai = awards["outcome_source"].ne("ai")

    print("1. Without AI labels (within-office AUROC, scored on the same non-AI-labelled awards)")
    for name, (tr, sc) in exams(awards).items():
        sc = sc[not_ai[sc.index]]
        tr_no_ai = tr[not_ai[tr.index]]
        print(f"  {name}: scored on {len(sc)} awards")
        print(f"    with AI labels    ({len(tr)} train): {within_with_range(sc, lr_scores(X, tr, sc), X)}")
        print(f"    without AI labels ({len(tr_no_ai)} train): {within_with_range(sc, lr_scores(X, tr_no_ai, sc), X)}")

    print("\n2. Reasons from the facts only (hand reasons replaced by the parser's reason)")
    seen_ruling = awards["reason_source"].isin(["hand", "final"])
    facts_reason = awards["reason_guess"].where(awards["reason_guess"].ne("UNKNOWN"), "")
    X_facts = f.build_features(awards.assign(reason_true=awards["reason_true"].where(~seen_ruling, facts_reason)))
    print(f"  reasons replaced: {int(seen_ruling.sum())} awards in all years")
    for name, (tr, sc) in exams(awards).items():
        print(f"  {name}: as built {within_with_range(sc, lr_scores(X, tr, sc), X)}"
              f" | facts-only reasons {within_with_range(sc, lr_scores(X_facts, tr, sc), X_facts)}")

    print("\n3. Honest chances (five bands of predicted chance; a well-calibrated model has similar numbers in each row)")
    for name, (tr, sc) in exams(awards).items():
        p = lr_scores(X, tr, sc)
        y = sc["target"].astype(int).to_numpy()
        real, predicted = calibration_curve(y, p, n_bins=5, strategy="quantile")
        print(f"  {name}: Brier {e.brier(y, p):.3f}; average predicted {p.mean():.0%} vs real {y.mean():.0%}")
        for pr, rl in zip(predicted, real):
            print(f"    predicted {pr:.0%} -> really won {rl:.0%}")


if __name__ == "__main__":
    main()
