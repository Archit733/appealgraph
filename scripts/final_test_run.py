"""
Phase 3, the one-time final test run. Scores the chosen model on the locked test years ONCE and logs it.

Usage (from the repo root):
    python3 scripts/final_test_run.py --dry-run   # same steps, scored on 2011-12 instead; nothing logged
    python3 scripts/final_test_run.py             # the real, one-time run on 2013-14 and 2016-17; logged

Chosen before this run (on practice years only): logistic regression, the 6 approved facts, C=0.3,
trained on 2004-10, calibrator fitted on 2011-12. "Office only" is run alongside for comparison.
Each model is logged once in docs/test_runs.md; the log refuses a second run of the same model.
Awards with a guessed year are left out of scoring (rows_for). Prints numbers only, never award text.
"""

import argparse
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).parent
LOG = Path("docs/test_runs.md")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


tb = load(HERE / "train_baselines.py", "train_baselines")
tl = load(HERE / "tune_logistic.py", "tune_logistic")
f, e = tb.f, tb.e
NUMS = tl.NUM_SETS["with year"]
COLS = tb.CATS + NUMS
MODELS = {"logistic regression, 6 facts, C=0.3, calibrated on 2011-12": "main",
          "office only (comparison)": "office"}


def scores(y, p, office):
    both = np.column_stack([p, pd.factorize(office)[0]])
    out = {"n": len(y), "real win rate": float(y.mean()), "average predicted": float(np.mean(p)), "Brier": e.brier(y, p)}
    lo, hi = e.bootstrap_interval(y, p, e.brier, n=tb.N_BOOT, seed=tb.SEED)
    out["Brier 95%"] = f"[{lo:.3f}, {hi:.3f}]"
    if e.varies_within_groups(p, office):  # the model can rank cases inside at least one office
        out["within-office AUROC"] = tb.within(y, both)
        lo, hi = e.bootstrap_interval(y, both, tb.within, n=tb.N_BOOT, seed=tb.SEED)
        out["within-office 95%"] = f"[{lo:.3f}, {hi:.3f}]"
    else:
        out["within-office AUROC"] = 0.5
    out["plain AUROC"] = e.auroc(y, p)
    return out


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    dry = parser.parse_args().dry_run

    if not dry:
        logged = e._logged_models(LOG.read_text()) if LOG.exists() else set()
        already = [m for m in MODELS if m in logged]
        if already:
            raise SystemExit(f"Stopped: already run on the test set: {already}. Each model gets one final test run.")

    awards = pd.read_csv(tb.DATA, dtype=str, keep_default_na=False)
    X = f.build_features(awards)
    f.check_allowed(COLS)
    train, val = f.rows_for(awards, "train"), f.rows_for(awards, "val")
    y_train, y_val = (r["target"].astype(int).to_numpy() for r in (train, val))

    main_model = tl.model(0.3, NUMS).fit(X.loc[train.index, COLS], y_train)
    cal = e.fit_calibrator(main_model.predict_proba(X.loc[val.index, COLS])[:, 1], y_val)
    office_model = tb.logistic(["office"], []).fit(X.loc[train.index, ["office"]], y_train)

    parts = {"2011-12 (dry run)": val} if dry else {
        "2013-14 test": f.rows_for(awards, "test", allow_test=True),
        "2016-17 shifted test": f.rows_for(awards, "shifted", allow_test=True)}

    results = {m: {} for m in MODELS}
    for part, rows in parts.items():
        y = rows["target"].astype(int).to_numpy()
        office = X.loc[rows.index, "office"].to_numpy()
        p_main = cal(main_model.predict_proba(X.loc[rows.index, COLS])[:, 1])
        p_office = office_model.predict_proba(X.loc[rows.index, ["office"]])[:, 1]
        for m, p in ((list(MODELS)[0], p_main), (list(MODELS)[1], p_office)):
            results[m][part] = scores(y, p, office)

    for m, by_part in results.items():
        print(f"\n{m}")
        for part, s in by_part.items():
            line = ", ".join(f"{k} {v:.3f}" if isinstance(v, float) else f"{k} {v}" for k, v in s.items())
            print(f"  {part}: {line}")
    if dry:
        print("\nDry run only: nothing logged. The test years were not touched.")
        return
    for m, by_part in results.items():
        flat = {f"{part}: {k}": v for part, s in by_part.items() for k, v in s.items()}
        e.log_test_run(LOG, m, flat, note="trained 2004-10; chosen on practice years only; guessed years left out")
    print(f"\nLogged in {LOG}. Do not run again.")


if __name__ == "__main__":
    main()
