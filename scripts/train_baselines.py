"""
Phase 3, first scores: baselines and two simple models, on two practice exams. The test years are never used.

Usage (from the repo root):
    python3 scripts/train_baselines.py

Practice exam 1: train 2004-08, score 2009-10. Practice exam 2: train 2004-10, score 2011-12.
The main score is within-office AUROC, because the books are lopsided by office in some years.
The test years stay locked (rows_for refuses them).
Inputs come only from features.build_features (the approved list). Prints numbers only, never award text.
"""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

ROOT = Path(__file__).parents[1]
DATA = Path("data/awards_v4.csv")
SEED, N_BOOT = 2026, 1000


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "src" / "appealgraph" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


f, e = load("features"), load("evaluate")
CATS = ["insurer", "office", "policy_category", "reason_true"]
NUMS = ["period_year", "insurer_past_win_rate"]


def logistic(cats, nums):
    steps = [("cat", OneHotEncoder(handle_unknown="ignore"), cats)]
    if nums:
        steps.append(("num", StandardScaler(), nums))
    return make_pipeline(ColumnTransformer(steps), LogisticRegression(max_iter=2000))


def tree():
    encode = ColumnTransformer([("cat", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1), CATS),
                                ("num", "passthrough", NUMS)])
    model = HistGradientBoostingClassifier(categorical_features=list(range(len(CATS))), max_depth=3, learning_rate=0.05,
                                           max_iter=200, random_state=SEED)
    return make_pipeline(encode, model)


def fit_all(X_train, y_train, X_score):
    """Every model, trained on one set of rows and scored on another. Inputs are checked against the approved list."""
    preds = {"always guess win": np.full(len(X_score), y_train.mean())}
    for name, model, cols in (("office only", logistic(["office"], []), ["office"]),
                              ("logistic regression", logistic(CATS, NUMS), CATS + NUMS),
                              ("tree model", tree(), CATS + NUMS)):
        f.check_allowed(cols)
        preds[name] = model.fit(X_train[cols], y_train).predict_proba(X_score[cols])[:, 1]
    return preds


def within(y, both):
    return e.within_group_auroc(y, both[:, 0], both[:, 1])


def report(title, rows_train, rows_score, X, plain=True):
    y_train, y = (r["target"].astype(int).to_numpy() for r in (rows_train, rows_score))
    office = X.loc[rows_score.index, "office"].to_numpy()
    preds = fit_all(X.loc[rows_train.index], y_train, X.loc[rows_score.index])
    used = [o for o in np.unique(office) if len(set(y[office == o])) == 2]
    print(f"\n=== {title}")
    print(f"train {len(rows_train)} awards ({y_train.mean():.0%} wins); scored on {len(rows_score)} awards ({y.mean():.0%} wins)")
    print(f"offices with both wins and losses (used for the within-office score): {len(used)}, "
          f"covering {int(np.isin(office, used).sum())} of {len(y)} awards")
    print(f"{'model':22} {'within-office AUROC':>20}  {'95% range':>14}" + (f"   {'plain AUROC':>11}  {'95% range':>14}" if plain else ""))
    codes = pd.factorize(office)[0]
    for name, p in preds.items():
        both = np.column_stack([p, codes])
        w = 0.5 if name in ("always guess win", "office only") else within(y, both)
        wlo, whi = (0.5, 0.5) if w == 0.5 else e.bootstrap_interval(y, both, within, n=N_BOOT, seed=SEED)
        line = f"{name:22} {w:20.3f}  [{wlo:.3f}, {whi:.3f}]"
        if plain:
            a = 0.5 if name == "always guess win" else e.auroc(y, p)
            alo, ahi = (0.5, 0.5) if a == 0.5 else e.bootstrap_interval(y, p, e.auroc, n=N_BOOT, seed=SEED)
            line += f"   {a:11.3f}  [{alo:.3f}, {ahi:.3f}]"
        print(line)
    print("  (always-guess and office-only cannot rank awards inside one office, so their within-office score is 0.5 by definition)")


def main():
    awards = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    X = f.build_features(awards)
    train, val = f.rows_for(awards, "train"), f.rows_for(awards, "val")
    early, late = f.split_train_by_year(train, 2008)
    report("Practice exam 1: train 2004-08, score 2009-10", early, late, X)
    report("Practice exam 2: train 2004-10, score 2011-12 (books here are lopsided by office, so read the within-office score)",
           train, val, X)
    print("\nA model really ranks cases if its within-office 95% range is entirely above 0.5.")


if __name__ == "__main__":
    main()
