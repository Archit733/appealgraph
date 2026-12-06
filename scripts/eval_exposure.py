"""
Checks for the exposure formula E = P x D x R - C, in two separate parts.

Usage (from the repo root; needs data/awards_v4.csv and data/finance/finance_amounts.csv):
    python3 scripts/eval_exposure.py --dry-run   # scored on 2011-12 (practice years); nothing logged
    python3 scripts/eval_exposure.py             # the one-time run on 2013-14 and 2016-17; logged in docs/test_runs.md

1. The chance P: average chance against the real win rate, over all win/loss awards.
2. The amount part D x R, on won awards that have both an awarded amount and a D: mean absolute error in rupees
   against the awarded amount, split by where D came from (the award's own amount, or the median of its top-5 earlier
   graph neighbours), with a baseline that always predicts the median 2004-10 award.
Why not one per-claim error of P x D x R? It is an expected value, an average over many claims, while each claim pays
either nothing or roughly its amount, so it is far from every single outcome even when it is right on average. And
most won awards have no readable awarded amount, so such a check would be mostly dismissals.
P: logistic regression, 6 facts, C=0.3, trained on 2004-10, calibrated on 2011-12 (in the dry run the calibrator saw
the same awards, which flatters P a little). R: per reason class from 2004-10 won awards, pooled when a class has
fewer than 5. Neighbours come from 2004-12 only. Prints numbers only, never award text.
DRAFT written by an AI agent: see the note in exposure.py.
"""

import argparse
import hashlib
import importlib.util
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
ROOT = HERE.parent
LOG = Path("docs/test_runs.md")
NAME = "exposure: amount part D x R vs awarded (D from top-5 graph neighbours), plus chance vs real wins"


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


def _cutoff(row):
    """The claim's date as YYYY-MM-DD; an undated award uses 1 January of its year (same rule as the features)."""
    date = pd.to_datetime(str(row["award_date"]).strip(), errors="coerce", format="%Y-%m-%d")
    if pd.notna(date):
        return date.strftime("%Y-%m-%d")
    year = pd.to_numeric(str(row["period_year"]).strip(), errors="coerce")
    return f"{int(year)}-01-01" if pd.notna(year) else "2004-01-01"


def score_part(rows, p, pool, amounts, rates):
    """One line per award: D (and where it came from), R, the chance, whether it was won, and the usable award."""
    out = []
    for (i, row), chance in zip(rows.iterrows(), p):
        query = {col: row[col] for col in se.LINK_POINTS}  # the claim's links only, never the decision clauses
        neighbours = se.graph_search(query, pool, _cutoff(row), k=5)
        d, source, _ = ex.disputed_amount(row["award_id"], row["disputed_usable"], neighbours, amounts)
        reason = ex._reason(row["reason_true"])
        won = str(row["outcome_true"]).strip().upper() in ex.WINS
        awarded = row["awarded_usable"] if won and pd.notna(row["awarded_usable"]) and row["awarded_usable"] > 0 else None
        paid = awarded if won else (0.0 if str(row["target"]).strip() in ("0", "0.0") else None)
        out.append({"chance": float(chance), "won": won, "d": d, "source": source, "r": rates[reason][0], "paid": paid,
                    "pooled": rates["_pooled"][0], "awarded": awarded, "cost": ex.cost(reason)})
    return pd.DataFrame(out)


def summary(df, constant):
    """Two separate checks: the chance against real wins (all awards), and the amount part D x R against what was
    awarded (won awards with an awarded amount and a D only). Per-claim error of P x D x R against a single outcome
    is not reported: an expected value is an average over many claims, so it is far from every single outcome."""
    res = {"n awards": len(df)}
    if df.empty:
        return res
    res["average chance"] = float(df["chance"].mean())
    res["real win rate"] = float(df["won"].mean())
    amt = df[df["awarded"].notna() & df["d"].notna()].copy()
    res["n amount check"] = len(amt)
    res["D found (any source)"] = int(df["d"].notna().sum())
    if len(amt):
        amt["pred"] = amt["d"] * amt["r"]
        err = (amt["pred"] - amt["awarded"]).abs()
        res["MAE D x R"] = float(err.mean())
        res["median abs error % of award"] = float((err / amt["awarded"]).median() * 100)
        res["MAE constant (median 2004-10 award)"] = float((constant - amt["awarded"]).abs().mean())
        res["median award"] = float(amt["awarded"].median())
        for src in ("real", "estimated"):
            part = amt[amt["source"] == src]
            res[f"n D {src}"] = len(part)
            if len(part):
                res[f"MAE D {src}"] = float((part["pred"] - part["awarded"]).abs().mean())
    # P x D against what was actually paid: real D only (no estimates), R taken as 1. Paid = the awarded amount for a
    # won award (left out when it was not recorded), 0 for a dismissed one.
    pd_ = df[(df["source"] == "real") & df["paid"].notna()].copy()
    res["P x D: n"] = len(pd_)
    if len(pd_):
        pd_["pred"] = pd_["chance"] * pd_["d"]
        err = (pd_["pred"] - pd_["paid"]).abs()
        res["P x D: of which won"] = int(pd_["won"].sum())
        res["P x D: of which dismissed"] = int((~pd_["won"]).sum())
        res["P x D: MAE"] = float(err.mean())
        res["P x D: median abs error"] = float(err.median())
        res["P x D: MAE without biggest 1"] = float(err.sort_values(ascending=False).iloc[1:].mean()) if len(err) > 1 else float("nan")
        res["P x D: MAE if P = average win rate"] = float((pd_["chance"].mean() * pd_["d"] - pd_["paid"]).abs().mean())
        res["P x D: MAE if predict 0"] = float(pd_["paid"].abs().mean())
        res["P x D: total predicted"] = float(pd_["pred"].sum())
        res["P x D: total actually paid"] = float(pd_["paid"].sum())
    return res


def hidden_d_check(pool, amounts, show_rows=True):
    """Harsha's idea tested directly, practice years only: for every 2004-12 award with a real disputed amount, hide
    it, estimate it from the median of its top-5 earlier graph neighbours (at least 2 known), and compare. The flat
    baseline is the median disputed amount of EARLIER awards only, so both sides see the same past."""
    known = pool[pool["disputed_usable"].notna() & (pool["disputed_usable"] > 0)]
    known_when = pd.to_datetime(known.apply(_cutoff, axis=1))
    out = []
    for _, row in known.iterrows():
        cut = _cutoff(row)
        query = {col: row[col] for col in se.LINK_POINTS}
        neighbours = [a for a in se.graph_search(query, pool, cut, k=5) if a != row["award_id"]]
        d, _, _ = ex.disputed_amount(row["award_id"], float("nan"), neighbours, amounts)
        earlier = known.loc[known_when < pd.Timestamp(cut), "disputed_usable"]
        flat = float(earlier.median()) if len(earlier) else None
        out.append({"real": float(row["disputed_usable"]), "est": d, "flat": flat})
    df = pd.DataFrame(out)
    got = df[df["est"].notna() & df["flat"].notna()].copy()
    res = {"awards with a real D": len(df), "estimate possible": len(got)}
    if got.empty:
        return res
    for name, col in (("neighbours", "est"), ("flat median", "flat")):
        err = (got[col] - got["real"]).abs()
        pct = err / got["real"] * 100
        top = err.sort_values(ascending=False)
        res[f"{name}: MAE"] = float(err.mean())
        res[f"{name}: MAE without biggest 1"] = float(top.iloc[1:].mean())
        res[f"{name}: MAE without biggest 3"] = float(top.iloc[3:].mean())
        res[f"{name}: biggest error share of total %"] = float(top.iloc[0] / err.sum() * 100)
        res[f"{name}: mean % error"] = float(pct.mean())
        res[f"{name}: median % error"] = float(pct.median())
        res[f"{name}: within 50% of real %"] = float((pct <= 50).mean() * 100)
    if show_rows:
        got["error"] = (got["est"] - got["real"]).abs()
        got["% error"] = got["error"] / got["real"] * 100
        print("\nEach award in the hidden-D check (amounts only, largest error first):")
        print(got.sort_values("error", ascending=False)[["real", "est", "error", "% error", "flat"]]
              .round(0).astype(int).to_string(index=False))
    return res


def dr_check(pool, show_rows=True):
    """D x R against the awarded amount, real amounts only (no estimates, no chance), 2004-12 won awards with both a
    disputed and an awarded amount. R for each award = median awarded / disputed of EARLIER such awards (at least 5),
    so no award helps predict itself. Baseline: the median award of earlier such awards."""
    won = pool["outcome_true"].astype(str).str.strip().str.upper().isin(ex.WINS)
    both = pool[won & (pool["disputed_usable"] > 0) & (pool["awarded_usable"] > 0)].copy()
    both["when"] = pd.to_datetime(both.apply(_cutoff, axis=1))
    both["share"] = both["awarded_usable"] / both["disputed_usable"]
    rows = []
    for _, row in both.sort_values("when").iterrows():
        earlier = both[both["when"] < row["when"]]
        if len(earlier) < ex.MIN_CLASS:
            continue
        r = float(earlier["share"].clip(upper=1.5).median())
        rows.append({"disputed": row["disputed_usable"], "R": r, "predicted": row["disputed_usable"] * r,
                     "awarded": row["awarded_usable"], "flat": float(earlier["awarded_usable"].median())})
    df = pd.DataFrame(rows)
    res = {"won awards with both amounts": len(both), "scored (5+ earlier ones for R)": len(df)}
    if df.empty:
        return res
    err = (df["predicted"] - df["awarded"]).abs()
    pct = err / df["awarded"] * 100
    res["D x R: MAE"] = float(err.mean())
    res["D x R: median abs error"] = float(err.median())
    res["D x R: MAE without biggest 1"] = float(err.sort_values(ascending=False).iloc[1:].mean()) if len(err) > 1 else float("nan")
    res["D x R: median % error"] = float(pct.median())
    res["D x R: within 20% of award %"] = float((pct <= 20).mean() * 100)
    res["D x R: exactly right (award = D x R) %"] = float((err < 1).mean() * 100)
    ferr = (df["flat"] - df["awarded"]).abs()
    res["flat median award: MAE"] = float(ferr.mean())
    res["flat median award: median % error"] = float((ferr / df["awarded"] * 100).median())
    res["median R used"] = float(df["R"].median())
    if show_rows:
        df["error"] = err
        print("\nEach won award in the D x R check (amounts only, largest error first):")
        print(df.sort_values("error", ascending=False)[["disputed", "R", "predicted", "awarded", "error", "flat"]]
              .round(2).to_string(index=False))
    return res


def _fmt(k, v):
    if not isinstance(v, float):
        return f"{k} {v}"
    if k == "median R used":
        return f"{k} {v:.2f}"
    if k in ("average chance", "real win rate"):
        return f"{k} {v:.0%}"
    if "%" in k:
        return f"{k} {v:.0f}%"
    return f"{k} ₹{v:,.0f}"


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
    won_train = base["awarded"].dropna()
    constant = float(won_train.median()) if len(won_train) else 0.0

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
        print(f"\n{part}:")
        for k, v in results[part].items():
            print("  " + _fmt(k, v))
    if dry:
        drc = dr_check(pool)
        print("\nD x R vs awarded, real amounts only, 2004-12 won awards (R from earlier awards only):")
        for k, v in drc.items():
            print("  " + _fmt(k, v))
        check = hidden_d_check(pool, amounts)
        print("\nHidden-D check, 2004-12 only (estimate each real disputed amount from its 5 most similar earlier awards):")
        for k, v in check.items():
            print("  " + _fmt(k, v))
        print("\nDry run only: nothing logged. The test years were not touched.")
        return
    flat = {f"{part}: {k}": (round(v, 3) if isinstance(v, float) else v) for part, s in results.items() for k, v in s.items()}
    e.log_test_run(LOG, NAME, flat, note="R from 2004-10 only; neighbours from 2004-12 only; MAE in rupees; chosen on 2011-12; finance-review-exposed test awards left out")
    print(f"\nLogged in {LOG}. Do not run again.")


if __name__ == "__main__":
    main()
