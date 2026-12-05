"""
Phase 5: run the assistant with the real local model on Archit's picked practice cases.

Usage (from the repo root):
    python3 scripts/run_assistant.py --limit 3   # first 3 picks; writes data/audit/assistant_runs.csv

Each pick (2011-12 only) becomes a claim form: date, insurer, office, policy type, reason and clauses from the award.
The facts text is left out of the claim so no award text (it can hold names) reaches the answer.
Tools see 2004-12 awards only. The chance comes from the Phase 3 logistic regression (6 facts, C=0.3) trained on
2004-10, with a range from 30 refits on resampled training data (no calibration: it would need 2011-12, the claims'
own years). Prints the answers, which are built only from tool results.
"""

import argparse
import csv
import hashlib
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
DATA = Path("data/awards_v4.csv")
TABLE = Path("data/reference/clause_table.csv")
PICKS = Path("data/audit/phase5_candidates.csv")
FINANCE = Path("data/finance/finance_amounts.csv")
OUT = Path("data/audit/assistant_runs.csv")
MODEL = "qwen3.5:9b"


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


a = load(ROOT / "src" / "appealgraph" / "assistant.py", "assistant")
t, f = a.tools_mod, load(ROOT / "src" / "appealgraph" / "features.py", "features")
c = load(ROOT / "src" / "appealgraph" / "clauses.py", "clauses")
mo = load(ROOT / "src" / "appealgraph" / "money.py", "money")
lc = load(ROOT / "scripts" / "leakage_checks.py", "leakage_checks")
tl = load(ROOT / "scripts" / "tune_logistic.py", "tune_logistic")
NUMS = tl.NUM_SETS["with year"]
COLS = ["insurer", "office", "policy_category", "reason_true"] + NUMS


def make_predict(awards):
    """Chance of winning from the Phase 3 model, with a range from refits on resampled 2004-10 data."""
    X = f.build_features(awards)
    train = f.rows_for(awards, "train")
    y = train["target"].astype(int).to_numpy()
    rng = np.random.default_rng(2026)
    models = [tl.model(0.3, NUMS).fit(X.loc[train.index, COLS], y)]
    for _ in range(30):
        i = rng.integers(0, len(train), len(train))
        models.append(tl.model(0.3, NUMS).fit(X.loc[train.index[i], COLS], y[i]))

    def predict(claim):
        x = f.features_for_claim(claim, awards)[COLS].to_frame().T  # same code as training (no skew)
        chances = [m.predict_proba(x)[0, 1] for m in models]
        return chances[0], float(np.percentile(chances[1:], 5)), float(np.percentile(chances[1:], 95))

    return predict


def load_history():
    """Amounts for the money tool: 2004-12 awards only, joined with Harsha's finance file. None if the file is missing
    (then the money tool says there are not enough earlier awards)."""
    if not (ROOT / FINANCE).exists():
        print(f"Note: {FINANCE} not found (run dvc pull); the money tool will have no history")
        return None
    awards = pd.read_csv(ROOT / DATA, dtype=str, keep_default_na=False)
    awards_md5 = hashlib.md5((ROOT / DATA).read_bytes()).hexdigest()  # refuse a finance file built from another dataset
    return mo.load_money_history(awards[awards["group"].isin(["train", "val"])], ROOT / FINANCE, awards_md5=awards_md5)


def build_tools(awards, table, predict, history):
    """The assistant's four tools. Used by this script, scripts/serve.py and scripts/quality_gate.py."""
    return {"similar_cases": lambda claim: t.similar_cases(claim, awards, k=5),
            "clause_info": lambda claim: t.clause_info(claim, table),
            "outcome_chance": lambda claim: t.outcome_chance(claim, predict),
            "money_at_stake": lambda claim: mo.money_at_stake(claim, history, predict)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=3)
    limit = parser.parse_args().limit
    awards = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    awards = c.add_clause_columns(awards[awards["group"].isin(["train", "val"]) & lc.is_split(awards)])  # 2004-12 only
    table = pd.read_csv(TABLE, dtype=str, keep_default_na=False)
    predict = make_predict(awards)
    history = load_history()
    tools = build_tools(awards, table, predict, history)
    disputed = {}  # each pick's disputed amount, from its facts only (Harsha's leakage rule), when it was read
    if history is not None:
        known = history[history["disputed_inr"].notna()]
        disputed = dict(zip(known["award_id"], known["disputed_inr"]))
    llm = a.ollama_llm(MODEL)
    picks = pd.read_csv(PICKS, dtype=str, keep_default_na=False)
    picks = picks[picks["pick_YN"].eq("Y")].merge(awards[["text_sha1", "policy_category"]], on="text_sha1").head(limit)

    rows = []
    for p in picks.itertuples():
        claim = {"claim_date": p.award_date, "insurer": p.insurer, "office": p.office, "policy_category": p.policy_category,
                 "reason": p.reason_true, "clauses": p.clauses_in_facts, "facts": "",
                 "disputed_inr": disputed.get(p.award_id)}
        r = a.answer_claim(claim, tools, llm)
        rows.append({"award_id": p.award_id, "real_outcome": p.outcome_true, "recommendation": r["recommendation"],
                     "citations_ok": r["citations_ok"], "tool_calls": ";".join(r["tool_calls"]), "answer": r["answer"]})
        print(f"\n=== {p.award_id} ({p.award_date}, {p.insurer}, {p.office}, reason {p.reason_true or '-'}, clauses {p.clauses_in_facts or '-'})")
        print(f"tools used: {r['tool_calls']} | citations ok: {r['citations_ok']} | recommendation: {r['recommendation']} "
              f"| real outcome: {p.outcome_true}")
        print("answer:", r["answer"])
        chance = r["tool_results"].get("outcome_chance")
        if chance:
            print(f"model chance: {chance['chance']:.0%} (range {chance['low']:.0%}-{chance['high']:.0%})")
        money = r["tool_results"].get("money_at_stake")
        if money:
            print(f"money at stake: {money['expected_payout']} (from {money['n_earlier']} earlier awards) {money['note']}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nSaved {len(rows)} runs to {OUT}")


if __name__ == "__main__":
    main()
