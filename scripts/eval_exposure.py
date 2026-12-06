"""
How close is the expected payout (P x D x R) to what the Ombudsman actually awarded? Mean absolute error in rupees.

Usage (from the repo root; needs data/awards_v4.csv and data/finance/finance_amounts.csv from `dvc pull`):
    python3 scripts/eval_exposure.py --dry-run   # scored on 2011-12 (practice years); nothing logged
    python3 scripts/eval_exposure.py             # the one-time run on 2013-14 and 2016-17; logged in docs/test_runs.md

What is compared, per award with a win/loss outcome:
- predicted: P x D x R (src/appealgraph/exposure.py). C is a cost of contesting, not a payment, so it is not in the
  comparison; the mean of E = P x D x R - C is printed alongside.
- actual: the awarded amount for a won award (unflagged, above 0); 0 for a dismissed award. Won awards with no usable
  awarded amount are left out (their real payout is unknown), and so are awards where D or R is missing.
P: the Phase 3 model (logistic regression, 6 facts, C=0.3, trained on 2004-10, calibrated on 2011-12).
   In the dry run the calibrator was fitted on the same 2011-12 awards, which flatters P a little.
R: per reason class, from 2004-10 won awards only. D neighbours: graph search over earlier 2004-12 awards only.
MAE is reported overall and split by D source (real / estimated), with two baselines on the same awards:
  - "single share": P x D x one pooled share (what the money tool does today).
  - "constant": the median actual payout of 2004-10 awards scored the same way.
Prints numbers only, never award text. DRAFT written by an AI agent: see the note in exposure.py.
"""

import argparse
import hashlib
import importlib.util
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parent
LOG = Path("docs/test_runs.md")
NAME = "exposure: P x D x R vs awarded (D from top-5 graph neighbours, R per reason class)"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ft = load(HERE / "final_test_run.py", "final_test_run")
ra = load(HERE / "run_assistant.py", "run_assistant")
ex = load(ROOT / "src" / "appealgraph" / "exposure.py", "appealgraph_exposure")
se = load(ROOT / "src" / "appealgraph" / "search.py", "appealgraph_search")
tb, tl, f, e = ft.tb, ft.tl, ft.f, ft.e


def actual_paid(row):
    out = str(row["outcome_true"]).strip().upper()
    if out == "DISMISSED":
        return 0.0
    if out in ex.WINS and pd.notna(row["awarded_usable"]) and row["awarded_usable"] > 0:
        return float(row["awarded_usable"])
    return None


def _cutoff(row):
    """The claim's date as YYYY-MM-DD; an undated award uses 1 January of its year (same rule as the features)."""
    date = pd.to_datetime(str(row["award_date"]).strip(), errors="coerce", format="%Y-%m-%d")
    if pd.notna(date):
        return date.strftime("%Y-%m-%d")
    year = pd.to_numeric(str(row["period_year"]).strip(), errors="coerce")
    return f"{int(year)}-01-01" if pd.notna(year) else "2004-01-01"


def score_part(rows, p, pool, amounts, rates):
    out = []
    for (i, row), chance in zip(rows.iterrows(), p):
        query = {col: row[col] for col in se.LINK_POINTS}  # the claim's links only, never the decision clauses
        cutoff = _cutoff(row)
        neighbours = se.graph_search(query, pool, cutoff, k=5)
        d, source, _ = ex.disputed_amount(row["award_id"], row["disputed_usable"], neighbours, amounts)
        reason = ex._reason(row["reason_true"])
        r = rates[reason][0]
        payout, exposure = ex.exposure(float(chance), d, r, ex.cost(reason))
        paid = actual_paid(row)
        if payout is None or paid is None:
            continue
        single = float(chance) * d * rates["_pooled"][0]
        out.append({"source": source, "predicted": payout, "exposure": exposure, "single": single, "actual": paid})
    return pd.DataFrame(out)


def summary(df, constant):
    res = {"n": len(df)}
    if df.empty:
        return res
    res["MAE P x D x R"] = float((df["predicted"] - df["actual"]).abs().mean())
    res["MAE single share"] = float((df["single"] - df["actual"]).abs().mean())
    res["MAE constant"] = float((constant - df["actual"]).abs().mean())
    for src in ("real", "estimated"):
        part = df[df["source"] == src]
        res[f"n D {src}"] = len(part)
        if len(part):
            res[f"MAE D {src}"] = float((part["predicted"] - part["actual"]).abs().mean())
    res["mean actual"] = float(df["actual"].mean())
    res["mean E (after C)"] = float(df["exposure"].mean())
    return res


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    dry = parser.parse_args().dry_run
    if not dry and LOG.exists() and NAME in e._logged_models(LOG.read_text()):
        raise SystemExit("Stopped: this exposure check was already run on the test set. One final run only.")

    awards = pd.read_csv(ROOT / ra.DATA, dtype=str, keep_default_na=False)
    awards_md5 = hashlib.md5((ROOT / ra.DATA).read_bytes()).hexdigest()
    awards = ra.c.add_clause_columns(awards)
    fin = pd.read_csv(ROOT / ra.FINANCE, dtype=str, keep_default_na=False)
    built = set(fin.get("source_dataset_md5", pd.Series(dtype=str)).astype(str).str.strip())
    if built != {awards_md5}:
        raise SystemExit("The finance file was built from a different awards dataset: rebuild it first.")
    flagged = fin["review_required"].astype(str).str.strip().str.lower().isin(("true", "1", "yes"))
    for col in ("disputed_inr", "awarded_inr"):
        fin[col.replace("_inr", "_usable")] = pd.to_numeric(fin[col], errors="coerce").where(~flagged)
    awards = awards.merge(fin[["award_id", "disputed_usable", "awarded_usable", "awarded_inr", "disputed_inr",
                               "review_required"]], on="award_id", how="left")

    # P: same model and calibrator as the Phase 3 final run
    X = f.build_features(awards)
    train, val = f.rows_for(awards, "train"), f.rows_for(awards, "val")
    model = tl.model(0.3, ft.NUMS).fit(X.loc[train.index, ft.COLS], train["target"].astype(int).to_numpy())
    cal = e.fit_calibrator(model.predict_proba(X.loc[val.index, ft.COLS])[:, 1], val["target"].astype(int).to_numpy())

    rates = ex.recovery_rates(awards[awards["group"].eq("train")])
    pool = awards[awards["group"].isin(["train", "val"])]  # neighbours never come from the test years
    amounts = dict(zip(pool["award_id"], pool["disputed_usable"]))

    p_train = cal(model.predict_proba(X.loc[train.index, ft.COLS])[:, 1])
    base = score_part(train, p_train, pool, amounts, rates)
    constant = float(base["actual"].median()) if len(base) else 0.0

    parts = {"2011-12 (dry run)": val} if dry else {
        "2013-14 test": f.rows_for(awards, "test", allow_test=True),
        "2016-17 shifted test": f.rows_for(awards, "shifted", allow_test=True)}
    print("R per reason class (from 2004-10 won awards):")
    for r, (rate, n, how) in rates.items():
        print(f"  {r:8} {'-' if rate is None else f'{rate:.2f}'}  n={n}  ({how})")
    exposed_file = ROOT / "data" / "finance" / "exposed_test_awards.txt"
    exposed = set(exposed_file.read_text().split()) if exposed_file.exists() else set()
    if not dry and not exposed_file.exists():
        raise SystemExit("data/finance/exposed_test_awards.txt not found: test-year finance results must leave out the "
                         "test awards seen during the finance review (AI_USAGE.md, Finance development disclosure)")
    results = {}
    for part, rows in parts.items():
        rows = rows[~rows["award_id"].isin(exposed)]
        p = cal(model.predict_proba(X.loc[rows.index, ft.COLS])[:, 1])
        results[part] = summary(score_part(rows, p, pool, amounts, rates), constant)
        line = ", ".join(f"{k} {v:,.0f}" if isinstance(v, float) else f"{k} {v}" for k, v in results[part].items())
        print(f"\n{part}: {line}")
    if dry:
        print("\nDry run only: nothing logged. The test years were not touched.")
        return
    flat = {f"{part}: {k}": (round(v) if isinstance(v, float) else v) for part, s in results.items() for k, v in s.items()}
    e.log_test_run(LOG, NAME, flat, note="R from 2004-10 only; neighbours from 2004-12 only; MAE in rupees; chosen on 2011-12; finance-review-exposed test awards left out")
    print(f"\nLogged in {LOG}. Do not run again.")


if __name__ == "__main__":
    main()
