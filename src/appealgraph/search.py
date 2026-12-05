"""
Search for similar earlier awards, and clause wording as it stood on a date (Phase 4).

Rules (pinned by tests/test_human_search.py, written by Archit first):
- earlier_awards: only awards already decided before the cutoff date. A dated award counts if its date is strictly
  before the cutoff; an undated award counts only from the year after its period_year.
- keyword_search: the k earlier awards whose facts part is most similar to the query, most similar first. Awards that
  share no words with the query are left out. It reads only pre_decision_text, never the decision part. The word
  weights are learned from the earlier awards only, so nothing from the future leaks in.
- clause_wording: the wording of a clause for one insurer on one date, or None if no version was in force then.
  It never borrows a newer, older or other insurer's version.
"""

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import linear_kernel

FACTS = "pre_decision_text"


def _date(value):
    return pd.to_datetime(str(value or "").strip(), errors="coerce", format="%Y-%m-%d")


def earlier_awards(awards, cutoff):
    cut = _date(cutoff)
    if pd.isna(cut):
        raise ValueError(f"cutoff must be a date like 2008-06-01, got {cutoff!r}")
    date = pd.to_datetime(awards["award_date"].fillna("").astype(str).str.strip(), errors="coerce", format="%Y-%m-%d")
    year = pd.to_numeric(awards["period_year"], errors="coerce")
    end_of_year = pd.to_datetime(year.astype("Int64").astype(str) + "-12-31", errors="coerce")
    available = date.fillna(end_of_year)  # an undated award is known only once its year is over
    return awards[available.lt(cut).fillna(False).astype(bool)]


def keyword_search(query, awards, cutoff, k=5, text_column=FACTS):
    if text_column != FACTS:
        raise ValueError(f"search reads only the facts part ({FACTS}), never the decision part; got {text_column!r}")
    pool = earlier_awards(awards, cutoff)
    texts = pool[FACTS].fillna("").astype(str)
    if pool.empty or not texts.str.strip().any():
        return []
    vectorizer = TfidfVectorizer(sublinear_tf=True)
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:  # no usable words in the earlier awards
        return []
    scores = linear_kernel(vectorizer.transform([str(query)]), matrix).ravel()
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    ids = pool["award_id"].tolist()
    return [ids[i] for i in order if scores[i] > 0][:k]


def clause_wording(table, clause, insurer, on_date):
    day = _date(on_date)
    if pd.isna(day):
        raise ValueError(f"on_date must be a date like 2014-06-01, got {on_date!r}")
    same = table[table["clause"].astype(str).str.strip().eq(str(clause).strip())
                 & table["insurer"].astype(str).str.strip().str.upper().eq(str(insurer).strip().upper())]
    for row in same.itertuples():
        start, end = _date(row.valid_from), _date(row.valid_to)
        if pd.notna(start) and start <= day and (pd.isna(end) or day <= end):
            return row.wording
    return None
