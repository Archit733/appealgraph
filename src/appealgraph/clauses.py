"""
Policy clause numbers cited in an award (Phase 4, step 1a).

Rules (pinned by tests/test_human_clauses.py, written by Archit first):
- find_clauses: numbers that follow "clause", "condition" or "exclusion" (optionally "No."), each listed once,
  sorted by number (4.1, 4.3, 4.10). "Section" (the law) and bare numbers are not policy clauses.
- add_clause_columns: clauses_in_facts from pre_decision_text only (the insurer's cited clause, known before the
  decision); clauses_in_decision from post_decision_text only (the Ombudsman's cited clause: for checking search
  results only, never a model input or a search key). Each column is the clause list joined with ";".
- quote_in_text: a quote counts only if it has at least 5 words and its exact words appear in the text (ignoring
  capital letters and extra spaces). This stops a language model's invented "quotes" from being used.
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


MIN_QUOTE_WORDS = 5


def _plain(text):
    text = str(text or "").replace("\u201c", '"').replace("\u201d", '"').replace("\u2018", "'").replace("\u2019", "'")
    return " ".join(text.lower().split())


def quote_in_text(quote, text):
    """True only if the quote has at least 5 words and appears word for word in the text."""
    q = _plain(quote)
    return len(q.split()) >= MIN_QUOTE_WORDS and q in _plain(text)
