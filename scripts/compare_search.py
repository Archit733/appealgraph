"""
Phase 4: compare hybrid search and graph search (keyword search as the baseline) on practice years only.

Usage (from the repo root):
    python3 scripts/compare_search.py

For each 2011-12 award that has a date and where the Ombudsman cited a clause, search the earlier 2004-12 awards and
check whether the top 5 include an award whose facts cite that same clause. The Ombudsman's clause is used only to
score the results, never to search. The test years are never loaded. Prints numbers only, never award text.
"""

import importlib.util
import random
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
EMBEDDINGS = Path("data/reference/embeddings_nomic.npz")
DATA = Path("data/awards_v4.csv")
K, SEED = 5, 2026


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load(ROOT / "src" / "appealgraph" / "search.py", "search")
c = load(ROOT / "src" / "appealgraph" / "clauses.py", "clauses")
lc = load(ROOT / "scripts" / "leakage_checks.py", "leakage_checks")
ae = load(ROOT / "scripts" / "audit_report.py", "audit_report")


def stored_embedder(pool):
    """Look up the saved meaning numbers by text; anything new goes to the local model."""
    saved = np.load(EMBEDDINGS, allow_pickle=True)
    by_sha = dict(zip(saved["text_sha1"], saved["vectors"]))
    known = {t: by_sha[h] for t, h in zip(pool[s.FACTS], pool["text_sha1"]) if h in by_sha}
    local = s.ollama_embedder(str(saved["model"]))
    return lambda texts: [known[t] if t in known else local([t])[0] for t in texts]


def main():
    awards = pd.read_csv(DATA, dtype=str, keep_default_na=False)  # dataset v2 (has the checked reasons)
    pool = c.add_clause_columns(awards[awards["group"].isin(["train", "val"]) & lc.is_split(awards)])
    queries = pool[pool["group"].eq("val") & pool["clauses_in_decision"].ne("") & pool["award_date"].ne("")]
    facts = dict(zip(pool["award_id"], pool["clauses_in_facts"]))
    embed = stored_embedder(pool)
    rng = random.Random(SEED)
    methods = ("random", "keyword", "hybrid", "graph")
    hits = {m: [] for m in methods}

    for q in queries.itertuples():
        earlier = s.earlier_awards(pool, q.award_date)["award_id"].tolist()
        if len(earlier) < K:
            continue
        want = set(q.clauses_in_decision.split(";"))
        query = {"insurer": q.insurer, "office": q.office, "reason_true": q.reason_true, "clauses_in_facts": q.clauses_in_facts}
        found = {"random": rng.sample(earlier, K),
                 "keyword": s.keyword_search(q.pre_decision_text, pool, q.award_date, k=K),
                 "hybrid": s.hybrid_search(q.pre_decision_text, pool, q.award_date, embed, k=K),
                 "graph": s.graph_search(query, pool, q.award_date, k=K)}
        for m, ids in found.items():
            hits[m].append(any(want & set(facts[a].split(";")) for a in ids))

    n = len(hits["random"])
    print(f"2011-12 awards tested: {n} (earlier awards searched: 2004-12 only)")
    print("Top 5 includes an earlier award whose facts cite the clause the Ombudsman cited:")
    for m in methods:
        k = sum(hits[m])
        lo, hi = ae.wilson_interval(k, n)
        print(f"  {m:8} {k}/{n} = {k / n:.0%}  (95% range {lo:.0%}-{hi:.0%})")
    for a, b in (("hybrid", "keyword"), ("graph", "keyword"), ("graph", "hybrid")):
        better = sum(x and not y for x, y in zip(hits[a], hits[b]))
        worse = sum(y and not x for x, y in zip(hits[a], hits[b]))
        print(f"  {a} vs {b}: {a} finds it where {b} does not: {better}; the other way round: {worse}")
    graph_has_clause = queries["clauses_in_facts"].ne("").mean()
    print(f"Note: {graph_has_clause:.0%} of these queries name a clause in their own facts, which graph search can use directly.")


if __name__ == "__main__":
    main()
