"""
Phase 4: the clause table. What each policy clause said, for which insurer, and when.

Usage (from the repo root):
    python3 scripts/build_clause_table.py   # -> data/reference/clause_table.csv (refuses to overwrite)

Three kinds of row:
- official:  wording from a public policy document filed with IRDAI (docs/rules_sources.md), with the period it applies to.
- quoted:    wording quoted inside an award (found by the local model, checked word for word, then marked Y by Archit),
             with the award's date as "seen on". No validity period is claimed.
- meaning:   what a clause number meant in the old standard Mediclaim policy of the public insurers, where no wording exists.
search.clause_wording only uses official rows (they have a period). Quoted rows are shown as evidence, with their date.
Prints counts only.
"""

import re
from pathlib import Path

import pandas as pd
import pdfplumber

WORDINGS = Path("data/reference/policy_wordings")
QUOTES = Path("data/reference/clause_quotes_check.csv")
AWARDS = Path("data/awards_v4.csv")
OUT = Path("data/reference/clause_table.csv")
COLUMNS = ["kind", "clause", "insurer", "valid_from", "valid_to", "seen_on", "wording", "source", "note"]

# Periods are the IRDAI filing years; exact start and end dates of each version are not known.
OFFICIAL = [("oriental_mediclaim_individual_2013-14.pdf", "Oriental Insurance", "2013-04-01", "2015-03-31"),
            ("oriental_mediclaim_individual_2015-16.pdf", "Oriental Insurance", "2015-04-01", "")]
NUMBERED = re.compile(r"^\s*(\d{1,2})\.(\d{1,2})\s+(?=\S)")

# Old standard Mediclaim (public insurers), from the project handoff and the official wordings, which agree on these.
MEANINGS = {"4.1": "Pre-existing disease excluded (for a set period of continuous cover)",
            "4.2": "Illness in the first 30 days of the policy excluded (accidents usually covered)",
            "4.3": "Named illnesses (for example cataract, hernia, piles) excluded in the first year or years",
            "4.8": "Convalescence, general debility, rest cure, congenital external disease and similar excluded",
            "4.10": "Hospital stay mainly for tests or evaluation (diagnostic only) excluded"}


def official_rows(path, insurer, start, end):
    with pdfplumber.open(path) as pdf:
        lines = "\n".join(p.extract_text() or "" for p in pdf.pages).splitlines()
    rows, current, section = [], None, 0
    for line in lines:
        m = NUMBERED.match(line)
        if m and int(m.group(1)) >= section:  # a number from an earlier section is a cross-reference, not a new clause
            if current:
                rows.append(current)
            section = int(m.group(1))
            current = {"clause": f"{m.group(1)}.{m.group(2)}", "text": line[m.end():].strip()}
        elif current:
            current["text"] += " " + line.strip()
    if current:
        rows.append(current)
    return [{"kind": "official", "clause": r["clause"], "insurer": insurer, "valid_from": start, "valid_to": end, "seen_on": "",
             "wording": " ".join(r["text"].split()), "source": path.name,
             "note": "period = IRDAI filing year (approximate)"} for r in rows]


def main():
    if OUT.exists():
        raise SystemExit(f"Stopped: {OUT} already exists, not overwriting")
    rows = []
    for name, insurer, start, end in OFFICIAL:
        rows += official_rows(WORDINGS / name, insurer, start, end)

    quotes = pd.read_csv(QUOTES, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    quotes = quotes[quotes["is_clause_wording_YN"].str.strip().str.upper().eq("Y")]
    for q in quotes.itertuples():
        rows.append({"kind": "quoted", "clause": q.clause, "insurer": q.insurer, "valid_from": "", "valid_to": "",
                     "seen_on": q.award_date, "wording": " ".join(q.quote.split()), "source": f"award {q.award_id}",
                     "note": "quoted inside an award; checked by hand"})

    for clause, meaning in MEANINGS.items():
        rows.append({"kind": "meaning", "clause": clause, "insurer": "public insurers (old standard Mediclaim)",
                     "valid_from": "", "valid_to": "", "seen_on": "", "wording": meaning, "source": "docs/HANDOFF.md, official wordings",
                     "note": "meaning only; exact pre-2012 wording not found"})

    table = pd.DataFrame(rows, columns=COLUMNS)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT, index=False, encoding="utf-8")
    print(f"{OUT}: {len(table)} rows; by kind {table['kind'].value_counts().to_dict()}")
    print("quoted clauses:", table[table["kind"].eq("quoted")]["clause"].value_counts().to_dict())
    print("official clauses per document:", table[table["kind"].eq("official")].groupby("source").size().to_dict())


if __name__ == "__main__":
    main()
