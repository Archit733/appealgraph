"""
Search for similar earlier awards, and clause wording as it stood on a date (Phase 4).

Rules (pinned by tests/test_human_search.py, written by Archit first):
- earlier_awards: only awards already decided before the cutoff date. A dated award counts if its date is strictly
  before the cutoff; an undated award counts only from the year after its period_year.
- keyword_search: the k earlier awards whose facts part is most similar to the query, most similar first. Awards that
  share no words with the query are left out. It reads only pre_decision_text, never the decision part. The word
  weights are learned from the earlier awards only, so nothing from the future leaks in.
- meaning_search: like keyword_search, but ranks by closeness in meaning (cosine similarity of numbers from an
  embedding model, passed in as `embed`). Only earlier awards' facts are ever sent to the model.
- hybrid_search: runs keyword and meaning search and merges the two lists (reciprocal rank fusion): each list gives an
  award 1 / (60 + its place), and the two are added. High in both comes first; found by only one still gets in.
- graph_search: ranks earlier awards by links shared with the query, not by text: same clause cited by the insurer
  (clauses_in_facts) 3 points, same reason 2, same insurer 1, same office 1. Most points first, then the more recent.
  Awards with 0 points are left out. Blank or UNKNOWN values never match. clauses_in_decision is never used.
- ollama_embedder: an `embed` function for a model on this laptop only. A non-local host or a cloud model is refused,
  because award text must never leave the laptop. Inside our container (APPEALGRAPH_IN_CONTAINER=1) the laptop is
  reached as host.docker.internal; that one address is allowed only there.
- clause_wording: the wording of a clause for one insurer on one date, or None if no version was in force then.
  It never borrows a newer, older or other insurer's version.
"""

import ipaddress
import json
import os
import urllib.request
from urllib.parse import urlparse

import numpy as np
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


def meaning_search(query, awards, cutoff, embed, k=5, text_column=FACTS):
    if text_column != FACTS:
        raise ValueError(f"search reads only the facts part ({FACTS}), never the decision part; got {text_column!r}")
    pool = earlier_awards(awards, cutoff)
    if pool.empty:
        return []
    docs = np.asarray(embed(pool[FACTS].fillna("").astype(str).tolist()), dtype=float)
    q = np.asarray(embed([str(query)])[0], dtype=float)
    norms = np.linalg.norm(docs, axis=1) * np.linalg.norm(q)
    scores = np.divide(docs @ q, norms, out=np.zeros(len(docs)), where=norms > 0)
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    ids = pool["award_id"].tolist()
    return [ids[i] for i in order][:k]


RRF_K = 60


def hybrid_search(query, awards, cutoff, embed, k=5, text_column=FACTS):
    if text_column != FACTS:
        raise ValueError(f"search reads only the facts part ({FACTS}), never the decision part; got {text_column!r}")
    depth = len(awards)
    points = {}
    for ranked in (keyword_search(query, awards, cutoff, k=depth), meaning_search(query, awards, cutoff, embed, k=depth)):
        for place, award_id in enumerate(ranked, start=1):
            points[award_id] = points.get(award_id, 0.0) + 1.0 / (RRF_K + place)
    return sorted(points, key=lambda a: -points[a])[:k]


LINK_POINTS = {"clauses_in_facts": 3, "reason_true": 2, "insurer": 1, "office": 1}
NO_VALUE = {"", "UNKNOWN", "NONE", "NAN"}


def _values(value, column):
    parts = str(value or "").split(";") if column == "clauses_in_facts" else [str(value or "")]
    return {p.strip().upper() for p in parts} - NO_VALUE


def graph_search(query, awards, cutoff, k=5):
    if "clauses_in_decision" in query:
        raise ValueError("graph search never uses the Ombudsman's decision clauses")
    pool = earlier_awards(awards, cutoff)
    if pool.empty:
        return []
    wanted = {col: _values(query.get(col, ""), col) for col in LINK_POINTS}
    points = pd.Series(0, index=pool.index)
    for col, worth in LINK_POINTS.items():
        if wanted[col]:
            points += pool[col].map(lambda v, w=wanted[col], c=col: worth if _values(v, c) & w else 0)
    date = pd.to_datetime(pool["award_date"].fillna("").astype(str).str.strip(), errors="coerce", format="%Y-%m-%d")
    year = pd.to_numeric(pool["period_year"], errors="coerce")
    when = date.fillna(pd.to_datetime(year.astype("Int64").astype(str) + "-12-31", errors="coerce"))
    ranked = pd.DataFrame({"id": pool["award_id"], "points": points, "when": when})
    ranked = ranked[ranked["points"] > 0].sort_values(["points", "when"], ascending=[False, False], kind="stable")
    return ranked["id"].head(k).tolist()


IN_CONTAINER = "APPEALGRAPH_IN_CONTAINER"


def _in_container():
    return os.environ.get(IN_CONTAINER) == "1"


def _is_local(host):
    name = urlparse(host).hostname or ""
    if name == "localhost":
        return True
    if name == "host.docker.internal":  # this laptop, seen from inside our container; allowed only there
        return _in_container()
    try:
        return ipaddress.ip_address(name).is_loopback
    except ValueError:
        return False


def ollama_embedder(model, host="http://127.0.0.1:11434", batch=32):
    """An embed function for a local Ollama model. Refuses other hosts and cloud models. Remembers texts it has seen."""
    if not _is_local(host):
        raise ValueError(f"embedding host must be this laptop (localhost), got {host!r}: award text never leaves the laptop")
    if "cloud" in model.lower():
        raise ValueError(f"{model!r} runs in the cloud; use a model that runs on this laptop")
    memory = {}

    def embed(texts):
        missing = [t for t in dict.fromkeys(texts) if t not in memory]
        for i in range(0, len(missing), batch):
            part = missing[i:i + batch]
            body = json.dumps({"model": model, "input": part, "truncate": True}).encode()
            req = urllib.request.Request(f"{host}/api/embed", body, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=600) as r:
                memory.update(zip(part, json.load(r)["embeddings"]))
        return [memory[t] for t in texts]

    return embed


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
