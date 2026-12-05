"""
Phase 3, small tuning of the logistic regression on practice exam 1 (train 2004-08, score 2009-10).

Usage (from the repo root):
    python3 scripts/tune_logistic.py

Tries a few settings and picks the best by within-office AUROC on exam 1. Exam 2 (2011-12) is shown only as a
check and is never used to choose. The test years are never used. Prints numbers only, never award text.

Settings tried:
- C: how strongly the model holds back from extreme guesses (smaller C = more careful).
- with or without the year: the year can only be extrapolated past the training years, which may mislead.
"""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("train_baselines", HERE / "train_baselines.py")
tb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tb)
f, e = tb.f, tb.e
C_VALUES = (0.01, 0.03, 0.1, 0.3, 1.0, 3.0)
NUM_SETS = {"with year": ["period_year", "insurer_past_win_rate"], "without year": ["insurer_past_win_rate"]}


def model(c, nums):
    encode = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), tb.CATS), ("num", StandardScaler(), nums)])
    return make_pipeline(encode, LogisticRegression(C=c, max_iter=2000))


def score(X, rows_train, rows_score, c, nums):
    cols = tb.CATS + nums
    f.check_allowed(cols)
    y_train = rows_train["target"].astype(int).to_numpy()
    p = model(c, nums).fit(X.loc[rows_train.index, cols], y_train).predict_proba(X.loc[rows_score.index, cols])[:, 1]
    y = rows_score["target"].astype(int).to_numpy()
    both = np.column_stack([p, pd.factorize(X.loc[rows_score.index, "office"])[0]])
    return tb.within(y, both), e.brier(y, p), both, y


def main():
    awards = pd.read_csv(tb.DATA, dtype=str, keep_default_na=False)
    X = f.build_features(awards)
    train, val = f.rows_for(awards, "train"), f.rows_for(awards, "val")
    early, late = f.split_train_by_year(train, 2008)

    results = []
    print(f"{'setting':24} {'exam 1 within-office':>20} {'exam 1 Brier':>13}   {'exam 2 within-office (check only)':>34}")
    for label, nums in NUM_SETS.items():
        for c in C_VALUES:
            w1, b1, _, _ = score(X, early, late, c, nums)
            w2, _, _, _ = score(X, train, val, c, nums)
            results.append((w1, -b1, label, c))
            print(f"{label + f', C={c}':24} {w1:20.3f} {b1:13.3f}   {w2:34.3f}")

    w1, _, label, c = max(results)
    nums = NUM_SETS[label]
    _, _, both1, y1 = score(X, early, late, c, nums)
    lo, hi = e.bootstrap_interval(y1, both1, tb.within, n=tb.N_BOOT, seed=tb.SEED)
    w2, b2, both2, y2 = score(X, train, val, c, nums)
    lo2, hi2 = e.bootstrap_interval(y2, both2, tb.within, n=tb.N_BOOT, seed=tb.SEED)
    print(f"\nChosen on exam 1: {label}, C={c}")
    print(f"  exam 1 within-office AUROC {w1:.3f} [{lo:.3f}, {hi:.3f}]")
    print(f"  exam 2 within-office AUROC {w2:.3f} [{lo2:.3f}, {hi2:.3f}], Brier {b2:.3f} (check only)")
    print("Before tuning (with year, C=1): exam 1 0.600, exam 2 0.746.")


if __name__ == "__main__":
    main()
