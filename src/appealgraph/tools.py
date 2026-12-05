"""
The assistant's tools (Phase 5). Plain functions with the safety rules built in, so the language model cannot break them.

Rules (pinned by tests/test_human_tools.py, written by Archit first):
- similar_cases: earlier awards only, found by graph search. (A hybrid top-up exists if an embed function is passed in,
  but no launcher passes one: in Phase 4 hybrid did no better than keyword search. So in practice it is graph only.)
  Each result says why it was picked. No award text is ever returned (it can hold names). Claims dated in the test
  years are refused unless allow_test=True.
- clause_info: for each clause in the claim, the official wording in force on the claim date for that insurer; else a
  wording quoted in an earlier award (with its date); else the clause's meaning, marked "not found for this period";
  else "not found". Wording is never borrowed from another period or insurer. It reads only public policy wording
  and checked quotes, no test-year awards, so it is not locked to practice years.
- outcome_chance: the model's chance with a range and a "weak evidence" warning.
- unsupported_citations: award IDs and clause numbers in an answer that no tool returned.
"""

import importlib.util
import re
from pathlib import Path

import pandas as pd

HERE = Path(__file__).parent
TEST_YEARS_START = "2013-01-01"
AWARD_ID = re.compile(r"\bA\d{5}\b")


def _load(name):
    spec = importlib.util.spec_from_file_location(f"appealgraph_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


search, clauses = _load("search"), _load("clauses")


def _check_date(claim, allow_test):
    day = pd.to_datetime(str(claim.get("claim_date", "")), errors="coerce", format="%Y-%m-%d")
    if pd.isna(day):
        raise ValueError("claim_date must be a date like 2011-06-01")
    if day >= pd.Timestamp(TEST_YEARS_START) and not allow_test:
        raise ValueError("claims dated in the test years (2013 on) are locked while developing; pass allow_test=True only "
                         "for the one logged final run")
    return claim["claim_date"]


def _same(a, b):
    a, b = str(a or "").strip().upper(), str(b or "").strip().upper()
    return a not in search.NO_VALUE and a == b


def _why(claim, row):
    want = {x.strip() for x in str(claim.get("clauses", "")).split(";") if x.strip()}
    have = {x.strip() for x in str(row.get("clauses_in_facts", "")).split(";") if x.strip()}
    reasons = [f"same clause {x}" for x in sorted(want & have, key=clauses._number_key)]
    for label, mine, theirs in (("reason", "reason", "reason_true"), ("insurer", "insurer", "insurer"), ("office", "office", "office")):
        if _same(claim.get(mine), row.get(theirs)):
            reasons.append(f"same {label}")
    return "; ".join(reasons)


def similar_cases(claim, awards, k=5, embed=None, allow_test=False):
    cutoff = _check_date(claim, allow_test)
    query = {"insurer": claim.get("insurer", ""), "office": claim.get("office", ""), "reason_true": claim.get("reason", ""),
             "clauses_in_facts": claim.get("clauses", "")}
    ids = search.graph_search(query, awards, cutoff, k=k)
    filled = []
    if embed is not None and len(ids) < k and str(claim.get("facts", "")).strip():
        filled = [a for a in search.hybrid_search(claim["facts"], awards, cutoff, embed, k=k) if a not in ids][:k - len(ids)]
    by_id = awards.set_index("award_id")
    out = []
    for award_id in ids + filled:
        row = by_id.loc[award_id]
        why = _why(claim, row) if award_id in ids else "similar wording in the facts"
        out.append({"award_id": award_id, "award_date": row.get("award_date", ""), "insurer": row.get("insurer", ""),
                    "office": row.get("office", ""), "reason": row.get("reason_true", ""),
                    "outcome": row.get("outcome_true", ""), "why": why})
    return out


def clause_info(claim, table):
    day = _check_date(claim, allow_test=True)  # public policy wording and checked quotes only: no test-year awards are read
    kind = table["kind"].astype(str)
    official = table[kind.eq("official")]
    out = []
    for clause in [x.strip() for x in str(claim.get("clauses", "")).split(";") if x.strip()]:
        same = table["clause"].astype(str).str.strip().eq(clause)
        wording = search.clause_wording(official, clause, claim.get("insurer", ""), day) if len(official) else None
        if wording is not None:
            out.append({"clause": clause, "wording": wording, "kind": "official",
                        "note": "official wording in force on the claim date for this insurer"})
            continue
        seen = pd.to_datetime(table["seen_on"].fillna("").astype(str), errors="coerce", format="%Y-%m-%d")
        quoted = table[kind.eq("quoted") & same & seen.lt(pd.Timestamp(day)).fillna(False).astype(bool)
                       & table["insurer"].astype(str).str.strip().str.upper().eq(str(claim.get("insurer", "")).strip().upper())]
        if len(quoted):
            q = quoted.loc[seen[quoted.index].idxmax()]
            out.append({"clause": clause, "wording": q["wording"], "kind": "quoted",
                        "note": f"official wording not found for this period; quoted in an earlier award dated {q['seen_on']}"})
            continue
        meaning = table[kind.eq("meaning") & same]
        if len(meaning):
            out.append({"clause": clause, "wording": meaning.iloc[0]["wording"], "kind": "meaning",
                        "note": "exact wording not found for this period; this is the clause's general meaning"})
            continue
        out.append({"clause": clause, "wording": "", "kind": "not found", "note": "no wording or meaning known for this clause"})
    return out


def outcome_chance(claim, predict):
    chance, low, high = (float(x) for x in predict(claim))
    if not low <= chance <= high:
        raise ValueError(f"the range must contain the chance: got {chance} in [{low}, {high}]")
    return {"chance": chance, "low": low, "high": high,
            "warning": "Weak evidence: on the locked test years this model was close to a coin flip at ranking cases "
                       "within an office, and its chances were far too hopeful in 2013-14 (docs/model_card.md). "
                       "Use only alongside the clauses and similar cases."}


def unsupported_citations(answer, tool_results):
    known_ids = {r.get("award_id") for r in tool_results.get("similar_cases", [])}
    known_clauses = {str(r.get("clause")) for r in tool_results.get("clause_info", [])}
    found = []
    for award_id in AWARD_ID.findall(str(answer)):
        if award_id not in known_ids and award_id not in found:
            found.append(award_id)
    for clause in clauses.find_clauses(answer):
        if clause not in known_clauses and clause not in found:
            found.append(clause)
    return found
