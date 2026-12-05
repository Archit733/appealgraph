"""
Phase 4, the one-time final search run on the locked test years, logged in docs/test_runs.md.

Usage (from the repo root):
    python3 scripts/final_search_run.py --dry-run   # same steps on 2011-12 only; nothing logged, test years not read
    python3 scripts/final_search_run.py             # the real, one-time run on 2013-14 and 2016-17; logged

For each test award that has a date and where the Ombudsman cited a clause, search the earlier awards and check
whether the top 5 include one whose facts cite that clause. The Ombudsman's clause only scores the results.
Methods were chosen on practice years only. Test-year facts are turned into meaning numbers only during the real run,
on this laptop (search.ollama_embedder). Each method is logged once; the log refuses a second run.
Prints numbers only, never award text.
"""

import argparse
import importlib.util
import random
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parents[1]
DATA = Path("data/awards_v4.csv")
EMBEDDINGS = Path("data/reference/embeddings_nomic.npz")
LOG = Path("docs/test_runs.md")
K, SEED = 5, 2026
METHODS = {"search: random 5 earlier awards (comparison)": "random", "search: keyword (baseline)": "keyword",
           "search: hybrid (keyword + meaning)": "hybrid", "search: graph (shared clause, reason, insurer, office)": "graph"}


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s = load(ROOT / "src" / "appealgraph" / "search.py", "search")
c = load(ROOT / "src" / "appealgraph" / "clauses.py", "clauses")
e = load(ROOT / "src" / "appealgraph" / "evaluate.py", "evaluate")
lc = load(ROOT / "scripts" / "leakage_checks.py", "leakage_checks")
ar = load(ROOT / "scripts" / "audit_report.py", "audit_report")


def embedder(pool):
    """Saved meaning numbers for 2004-12; any other facts are embedded now, in batches, on this laptop."""
    saved = np.load(EMBEDDINGS, allow_pickle=True)
    known = dict(zip(saved["text_sha1"], saved["vectors"]))
    local = s.ollama_embedder(str(saved["model"]))
    missing = [t for t, h in zip(pool[s.FACTS], pool["text_sha1"]) if h not in known]
    if missing:
        print(f"embedding {len(missing)} facts not yet embedded (local model)")
        local(missing)  # local() remembers them
    by_text = {t: known[h] for t, h in zip(pool[s.FACTS], pool["text_sha1"]) if h in known}
    return lambda texts: [by_text[t] if t in by_text else local([t])[0] for t in texts]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    dry = parser.parse_args().dry_run
    if not dry:
        logged = e._logged_models(LOG.read_text()) if LOG.exists() else set()
        if any(m in logged for m in METHODS):
            raise SystemExit("Stopped: the search methods were already run on the test set. Each gets one final run.")

    awards = pd.read_csv(DATA, dtype=str, keep_default_na=False)
    groups = ["train", "val"] if dry else ["train", "val", "test", "shifted"]
    pool = c.add_clause_columns(awards[awards["group"].isin(groups) & lc.is_split(awards)])
    parts = {"2011-12 (dry run)": ["val"]} if dry else {"2013-14 test": ["test"], "2016-17 shifted test": ["shifted"]}
    facts = dict(zip(pool["award_id"], pool["clauses_in_facts"]))
    embed = embedder(pool)
    rng = random.Random(SEED)

    results = {m: {} for m in METHODS}
    for part, part_groups in parts.items():
        queries = pool[pool["group"].isin(part_groups) & pool["clauses_in_decision"].ne("") & pool["award_date"].ne("")]
        hits = {key: [] for key in METHODS.values()}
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
            for key, ids in found.items():
                hits[key].append(any(want & set(facts[a].split(";")) for a in ids))
        for name, key in METHODS.items():
            k, n = sum(hits[key]), len(hits[key])
            lo, hi = ar.wilson_interval(k, n) if n else (0.0, 0.0)
            results[name][part] = {"n": n, "found in top 5": f"{k}/{n} = {k / n:.0%}" if n else "none",
                                   "95% range": f"{lo:.0%}-{hi:.0%}"}

    for name, by_part in results.items():
        print(f"\n{name}")
        for part, r in by_part.items():
            print(f"  {part}: " + ", ".join(f"{k} {v}" for k, v in r.items()))
    if dry:
        print("\nDry run only: nothing logged. The test years were not read.")
        return
    for name, by_part in results.items():
        flat = {f"{part}: {k}": v for part, r in by_part.items() for k, v in r.items()}
        e.log_test_run(LOG, name, flat, note="top 5 has an earlier award citing the Ombudsman's clause; chosen on 2011-12 only")
    print(f"\nLogged in {LOG}. Do not run again.")


if __name__ == "__main__":
    main()
