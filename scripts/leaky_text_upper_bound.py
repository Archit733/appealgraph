"""
Phase 3, the leaky text model: a WARNING SIGN ONLY, never a real result.

Usage (from the repo root):
    python3 scripts/leaky_text_upper_bound.py

The facts part (pre_decision_text) is written by the Ombudsman after deciding, and the ruling leaks into it in about
30% of awards. A model that reads it can partly "cheat". This script measures how much higher such a model scores than
the honest structured-fields model, on the same practice exams. The gap shows how far text-based results would be
inflated. The test years are never used.

This model deliberately reads pre_decision_text, which is NOT on the approved input list (features.ALLOWED).
It still refuses post_decision_text, outcomes and amounts (leakage_checks.assert_no_forbidden), and uses only awards
the parser split into facts and decision. Prints numbers only, never award text.
"""

import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

HERE = Path(__file__).parent


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tb = load(HERE / "train_baselines.py", "train_baselines")
tl = load(HERE / "tune_logistic.py", "tune_logistic")
lc = load(HERE / "leakage_checks.py", "leakage_checks")
f, e = tb.f, tb.e
TEXT = "pre_decision_text"


def text_model():
    return make_pipeline(TfidfVectorizer(min_df=3, max_features=20000, ngram_range=(1, 2), sublinear_tf=True),
                         LogisticRegression(C=1.0, max_iter=2000))


def within_range(y, p, office):
    both = np.column_stack([p, pd.factorize(office)[0]])
    w = tb.within(y, both)
    lo, hi = e.bootstrap_interval(y, both, tb.within, n=tb.N_BOOT, seed=tb.SEED)
    return w, lo, hi


def main():
    awards = pd.read_csv(tb.DATA, dtype=str, keep_default_na=False)
    lc.assert_no_forbidden([TEXT])
    X = f.build_features(awards)
    split = lc.is_split(awards)
    train, val = f.rows_for(awards, "train"), f.rows_for(awards, "val")
    early, late = f.split_train_by_year(train, 2008)
    nums = tl.NUM_SETS["with year"]
    cols = tb.CATS + nums
    f.check_allowed(cols)

    print("Within-office AUROC on the same awards (only awards split into facts and decision). 0.5 = coin flip.\n")
    print(f"{'exam':30} {'awards':>6}   {'honest model (6 facts)':>24}   {'leaky text model':>22}   {'gap':>6}")
    for name, (tr, sc) in {"exam 1 (2004-08 -> 2009-10)": (early, late), "exam 2 (2004-10 -> 2011-12)": (train, val)}.items():
        tr, sc = tr[split[tr.index]], sc[split[sc.index]]
        y_tr, y = tr["target"].astype(int).to_numpy(), sc["target"].astype(int).to_numpy()
        office = X.loc[sc.index, "office"].to_numpy()
        honest = tl.model(0.3, nums).fit(X.loc[tr.index, cols], y_tr).predict_proba(X.loc[sc.index, cols])[:, 1]
        leaky = text_model().fit(awards.loc[tr.index, TEXT], y_tr).predict_proba(awards.loc[sc.index, TEXT])[:, 1]
        (h, hlo, hhi), (t, tlo, thi) = within_range(y, honest, office), within_range(y, leaky, office)
        print(f"{name:30} {len(sc):6}   {h:.3f} [{hlo:.3f}, {hhi:.3f}]   {t:.3f} [{tlo:.3f}, {thi:.3f}]   {t - h:+.3f}")
    print("\nThe gap is how much reading the leaky facts text inflates the score. Never report the text model as a real result.")


if __name__ == "__main__":
    main()
