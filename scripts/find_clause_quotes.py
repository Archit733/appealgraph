"""
Phase 4, step 1b: find policy-clause wording quoted inside awards, using the local model only.

Usage (from the repo root):
    python3 scripts/find_clause_quotes.py   # -> data/reference/clause_quotes.csv (continues where it stopped)

For each 2004-12 award split into facts and decision, and each clause number named in its facts part, the local
model is asked whether the facts quote that clause's own words, and to copy them. A quote is kept as verified only if
clauses.quote_in_text finds it word for word in the award (at least 5 words). The test years are never read.
Only the facts part is sent to the model. The output holds award text, so it stays in data/ (never in Git).
Prints counts only.
"""

import csv
import importlib.util
import json
import time
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).parents[1]
OUT = Path("data/reference/clause_quotes.csv")
FIELDS = ["text_sha1", "clause", "quoted_ai", "quote", "verified"]


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


lab = load(ROOT / "scripts" / "label_with_local_llm.py", "label_with_local_llm")
lc = load(ROOT / "scripts" / "leakage_checks.py", "leakage_checks")
c = load(ROOT / "src" / "appealgraph" / "clauses.py", "clauses")

PROMPT = """Below is the facts part of an Indian Insurance Ombudsman award.
Does it quote the actual wording of policy clause {clause} (the clause's own words, not someone's summary of it)?
If yes, set quoted to true and copy those words exactly as they are written, without changing anything.
If not, set quoted to false and leave quote empty.

FACTS:
{text}"""


def ask(clause, text):
    body = {"model": lab.MODEL, "prompt": PROMPT.format(clause=clause, text=text), "stream": False, "think": False,
            "format": {"type": "object", "properties": {"quoted": {"type": "boolean"}, "quote": {"type": "string"}},
                       "required": ["quoted", "quote"]},
            "options": {"temperature": 0, "seed": 2026, "num_ctx": 8192, "num_predict": 400}}
    req = urllib.request.Request(f"{lab.HOST}/api/generate", json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:
        reply = json.load(r).get("response", "")
    try:
        parsed = json.loads(reply)
        return bool(parsed.get("quoted")), str(parsed.get("quote") or "")
    except (ValueError, AttributeError):
        return False, ""


def pairs():
    awards = lc.load()
    dev = awards[awards["group"].isin(["train", "val"]) & lc.is_split(awards)]
    dev = c.add_clause_columns(dev)
    return [(r.text_sha1, clause, r.pre_decision_text)
            for r in dev.itertuples() for clause in r.clauses_in_facts.split(";") if clause]


def main():
    lab.check_local(lab.MODEL, lab.HOST)
    todo = pairs()
    done = set()
    if OUT.exists():
        prev = pd.read_csv(OUT, dtype=str, keep_default_na=False)
        done = set(zip(prev["text_sha1"], prev["clause"]))
    print(f"{len(todo)} award-clause pairs from 2004-12; {len(done)} already done")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    new, t = not OUT.exists(), time.time()
    with OUT.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, FIELDS)
        if new:
            w.writeheader()
        for sha, clause, text in todo:
            if (sha, clause) in done:
                continue
            quoted, quote = ask(clause, text)
            ok = quoted and c.quote_in_text(quote, text)
            w.writerow({"text_sha1": sha, "clause": clause, "quoted_ai": "Y" if quoted else "N",
                        "quote": quote if quoted else "", "verified": ok})
            f.flush()
    res = pd.read_csv(OUT, dtype=str, keep_default_na=False)
    print(f"done in {time.time() - t:.0f} s; pairs: {len(res)}; model said quoted: {int(res['quoted_ai'].eq('Y').sum())}; "
          f"verified word for word: {int(res['verified'].eq('True').sum())}")
    v = res[res["verified"].eq("True")]
    print("verified quotes by clause:", v["clause"].value_counts().head(12).to_dict())


if __name__ == "__main__":
    main()
