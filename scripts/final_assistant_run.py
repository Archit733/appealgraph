"""
Phase 5, the one-time final assistant run on the locked test years, judged by automatic checks, logged once.

Usage (from the repo root):
    python3 scripts/final_assistant_run.py --dry-run   # 3 practice cases (2011-12); nothing logged, test years not read
    python3 scripts/final_assistant_run.py             # 15 random 2013-14 + 15 random 2016-17 claims; logged

Claims are built like scripts/run_assistant.py (claim form from the award, facts left out). Only awards with a date,
a win-or-lose outcome and a real year are sampled. Tools search awards dated before each claim. The chance comes from
the Phase 3 model trained on 2004-10 and calibrated on 2011-12 (as in the final model test).
Checks: made-up citations, tools used, how often it passes to a human, and whether firm answers were right
(settle = patient won, stand firm = patient lost). Prints counts only.
"""

import argparse
import csv
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
LOG = Path("docs/test_runs.md")
OUT = Path("data/audit/assistant_test_runs.csv")
NAME = "assistant: local qwen3.5:9b + tools + 4-of-5 rule"
PER_PERIOD, SEED = 15, 2026
WINS = ("ALLOWED", "PARTLY_ALLOWED")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ra = load(ROOT / "scripts" / "run_assistant.py", "run_assistant")
a, t, f, e = ra.a, ra.t, ra.f, load(ROOT / "src" / "appealgraph" / "evaluate.py", "evaluate")


def calibrated(predict, awards):
    """Fit the calibrator on 2011-12 chances, as in the Phase 3 final run."""
    val = f.rows_for(awards, "val")
    chances = [predict({"claim_date": r.award_date or f"{r.period_year[:4]}-07-01", "insurer": r.insurer, "office": r.office,
                        "policy_category": r.policy_category, "reason": r.reason_true})[0] for r in val.itertuples()]
    cal = e.fit_calibrator(chances, val["target"].astype(int).to_numpy())

    def predict_cal(claim):
        chance, low, high = predict(claim)
        return tuple(float(x) for x in cal(np.array([chance, low, high])))

    return predict_cal


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    dry = parser.parse_args().dry_run
    if not dry and LOG.exists() and NAME in e._logged_models(LOG.read_text()):
        raise SystemExit("Stopped: the assistant was already run on the test set. It gets one final run.")

    awards = pd.read_csv(ra.DATA, dtype=str, keep_default_na=False)
    groups = ["train", "val"] if dry else ["train", "val", "test", "shifted"]
    awards = ra.c.add_clause_columns(awards[awards["group"].isin(groups) & ra.lc.is_split(awards)])
    table = pd.read_csv(ra.TABLE, dtype=str, keep_default_na=False)
    predict = ra.make_predict(awards[awards["group"].isin(["train", "val"])])
    if not dry:
        predict = calibrated(predict, awards[awards["group"].isin(["train", "val"])])
    tools = {"similar_cases": lambda claim: t.similar_cases(claim, awards, k=5, allow_test=True),
             "clause_info": lambda claim: t.clause_info(claim, table),
             "outcome_chance": lambda claim: t.outcome_chance(claim, predict)}
    llm = a.ollama_llm(ra.MODEL)

    usable = awards[awards["award_date"].ne("") & awards["target"].ne("") & awards["year_estimated"].ne("True")]
    periods = {"2011-12 (dry run)": usable[usable["group"].eq("val")].sample(3, random_state=SEED)} if dry else {
        "2013-14 test": usable[usable["group"].eq("test")].sample(PER_PERIOD, random_state=SEED),
        "2016-17 shifted test": usable[usable["group"].eq("shifted")].sample(PER_PERIOD, random_state=SEED)}

    rows, summary = [], {}
    for period, sample in periods.items():
        stats = {"n": 0, "citations ok": 0, "used similar cases": 0, "used clause info": 0, "used chance": 0,
                 "pass to a human": 0, "firm answers": 0, "firm answers right": 0}
        for p in sample.itertuples():
            claim = {"claim_date": p.award_date, "insurer": p.insurer, "office": p.office, "policy_category": p.policy_category,
                     "reason": p.reason_true, "clauses": p.clauses_in_facts, "facts": ""}
            r = a.answer_claim(claim, tools, llm, allow_test=True)
            won = p.outcome_true in WINS
            firm = r["recommendation"] in ("settle", "stand firm")
            right = (r["recommendation"] == "settle" and won) or (r["recommendation"] == "stand firm" and not won)
            stats["n"] += 1
            stats["citations ok"] += bool(r["citations_ok"])
            for key, tool in (("used similar cases", "similar_cases"), ("used clause info", "clause_info"), ("used chance", "outcome_chance")):
                stats[key] += tool in r["tool_calls"]
            stats["pass to a human"] += r["recommendation"] == "pass to a human"
            stats["firm answers"] += firm
            stats["firm answers right"] += firm and right
            rows.append({"period": period, "award_id": p.award_id, "real_outcome": p.outcome_true, **{k: r[k] for k in
                         ("recommendation", "citations_ok")}, "tool_calls": ";".join(r["tool_calls"]), "answer": r["answer"]})
        summary[period] = stats
        print(f"{period}: " + ", ".join(f"{k} {v}" for k, v in stats.items()))

    if dry:
        print("Dry run only: nothing logged. The test years were not read.")
        return
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    flat = {f"{period}: {k}": v for period, stats in summary.items() for k, v in stats.items()}
    e.log_test_run(LOG, NAME, flat, note="15 random claims per test period; facts left out; automatic checks only")
    print(f"Logged in {LOG}; answers in {OUT}. Do not run again.")


if __name__ == "__main__":
    main()
