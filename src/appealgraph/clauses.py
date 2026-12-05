"""
Policy clause numbers cited in an award (Phase 4, step 1a).

Rules (pinned by tests/test_human_clauses.py, written by Archit first):
- find_clauses: numbers that follow "clause", "condition" or "exclusion" (optionally "No."), each listed once,
  sorted by number (4.1, 4.3, 4.10). "Section" (the law) and bare numbers are not policy clauses.
- add_clause_columns: clauses_in_facts from pre_decision_text only (the insurer's cited clause, known before the
  decision); clauses_in_decision from post_decision_text only (the Ombudsman's cited clause: for checking search
  results only, never a model input or a search key). Each column is the clause list joined with ";".
"""

import re

CLAUSE_RE = re.compile(
    r"\b(?:clause|condition|exclusion)s?\s*(?:clause\s*)?(?:no\.?\s*)?(\d{1,2}(?:\.\d{1,2}){0,2})\b(?!\.\d)",
    re.IGNORECASE,
)


def _number_key(clause):
    return tuple(int(part) for part in clause.split("."))


def find_clauses(text):
    found = {m.group(1) for m in CLAUSE_RE.finditer(str(text or ""))}
    return sorted(found, key=_number_key)


def add_clause_columns(awards):
    out = awards.copy()
    out["clauses_in_facts"] = out["pre_decision_text"].map(lambda t: ";".join(find_clauses(t)))
    out["clauses_in_decision"] = out["post_decision_text"].map(lambda t: ";".join(find_clauses(t)))
    return out
