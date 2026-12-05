"""
Phase 2 leakage checks. Prints counts only, never award text.

Usage (from the repo root):
    python3 scripts/leakage_checks.py   # data/awards_v3.csv -> printed counts + data/audit/verdict_hits_to_review.csv (local, has text)

1. Ruling words in pre_decision_text (train + validation), wider than the parser's own list.
2. Length probe: text length alone, trained on train, scored on validation. Must be no better than guessing.
3. Near-copies and shared case numbers across year groups (compares test years too, but only counts matches).
4. Dates: estimated years, missing years, awards dated before their complaint.

Labels are still the parser's guesses, so check 2 is provisional until dataset v2 is frozen.
"""

import re
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

DATA = Path("data/awards_v3.csv")
REVIEW = Path("data/audit/verdict_hits_to_review.csv")
GROUPS = ("train", "val", "test", "shifted")
WON, LOST = ("ALLOWED", "PARTLY_ALLOWED"), ("DISMISSED",)
FORBIDDEN = {"post_decision_text", "outcome_guess", "awarded_amount_guess", "outcome_true"}
N_HASH, BANDS, SHINGLE, MIN_JACCARD, MIN_WORDS, SEED = 128, 32, 5, 0.8, 20, 2026

WIDE_VERDICT = [
    ("dismissed_or_allowed", r"(?:complaint|petition|appeal|case|claim)\s+(?:is|was|stands|has\s+been|be)\s+(?:\w+\s+){0,2}(?:allowed|dismissed|rejected\s+by\s+(?:the\s+)?(?:forum|ombudsman)|disposed)"),
    ("directed", r"\b(?:directed|ordered)\s+(?:to|that)\b|\bI\s+(?:hereby\s+)?direct\b|\bdirection\s+(?:is|was)\s+given"),
    ("set_aside_or_upheld", r"\bset\s+aside\b|\bupheld\b|\bupholds?\b"),
    ("held_that", r"\b(?:forum|ombudsman|authority|office)\s+(?:has\s+)?(?:held|concluded|observed|opined|decided|feels?|finds?)\b|\bit\s+(?:is|was)\s+held\b|\bI\s+(?:hold|find|conclude)\b"),
    ("award_passed", r"\baward\s+(?:is|was)\s+passed\b|\bhereby\s+awarded\b|\bis\s+awarded\b|\bex[\s-]?gratia\b"),
    ("justified", r"(?:repudiation|rejection|decision)[^.]{0,60}?\b(?:is|was)\s+(?:not\s+)?(?:justified|tenable|sustainable|in\s+order|proper|valid)\b"),
    ("merit", r"\bdevoid\s+of\s+merit|\bno\s+merit\b|\bbenefit\s+of\s+(?:the\s+)?doubt\b"),
]
WIDE_VERDICT = [(name, re.compile(pat, re.I)) for name, pat in WIDE_VERDICT]


def group_of_year(year):
    y = pd.to_numeric(year, errors="coerce")
    if pd.isna(y):
        return "none"
    for name, lo, hi in (("train", 2004, 2010), ("val", 2011, 2012), ("test", 2013, 2014), ("shifted", 2016, 2017)):
        if lo <= y <= hi:
            return name
    return "none"


def is_split(df):
    return ~df["split_method"].str.startswith("none")


def verdict_hits(text):
    return [(name, m.start(), m.end()) for name, pat in WIDE_VERDICT for m in pat.finditer(text)]


def assert_no_forbidden(columns):
    bad = sorted(FORBIDDEN & set(columns))
    if bad:
        raise ValueError(f"model inputs must not include {bad}")


# ----------------------------------------------------------------- length probe
def probe_rows(df):
    ok = df[is_split(df) & df["outcome_guess"].isin(WON + LOST)]
    return ok[ok["group"].eq("train")], ok[ok["group"].eq("val")]


def length_features(text):
    words = len(text.split())
    sents = max(1, len(re.findall(r"[.!?](?:\s|$)", text)))
    return [np.log1p(len(text)), np.log1p(words), np.log1p(sents), words / sents]


def length_probe(df, n_boot=1000):
    """Does text length predict the outcome beyond what the office already tells us?

    Model A uses office only; model B uses office plus length. Both are trained on train and scored on validation.
    at_chance is False only when B beats A with the whole 95% bootstrap range of the AUROC gain above zero.
    Office matters because win rates differ widely by office, and length differs by office too (the v1 false alarm).
    """
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    train, val = probe_rows(df)
    assert_no_forbidden(["office", "pre_decision_text"])
    offices = sorted(train["office"].unique())

    def features(d, with_length):
        x = np.array([[o == name for name in offices] for o in d["office"]], dtype=float)
        if with_length:
            x = np.hstack([x, np.array([length_features(t) for t in d["pre_decision_text"]])])
        return x

    y_train, y_val = (d["outcome_guess"].isin(WON).to_numpy().astype(int) for d in (train, val))
    if len(set(y_train)) < 2 or len(set(y_val)) < 2:
        raise ValueError("train and validation both need wins and losses")
    scores = []
    for with_length in (False, True):
        model = make_pipeline(StandardScaler(), LogisticRegression()).fit(features(train, with_length), y_train)
        scores.append(model.predict_proba(features(val, with_length))[:, 1])
    office_only, office_length = scores

    rng, gains = np.random.default_rng(SEED), []
    for _ in range(n_boot):
        i = rng.integers(0, len(y_val), len(y_val))
        if 0 < y_val[i].sum() < len(i):
            gains.append(roc_auc_score(y_val[i], office_length[i]) - roc_auc_score(y_val[i], office_only[i]))
    lo, hi = np.percentile(gains, [2.5, 97.5])
    auc_a, auc_b = roc_auc_score(y_val, office_only), roc_auc_score(y_val, office_length)
    return {"auroc_office": round(float(auc_a), 4), "auroc_office_length": round(float(auc_b), 4), "gain": round(float(auc_b - auc_a), 4),
            "low": round(float(lo), 4), "high": round(float(hi), 4), "at_chance": bool(lo <= 0),
            "n_train": len(train), "n_val": len(val)}


# ----------------------------------------------------------------- copies across groups
def shingles(text):
    w = re.findall(r"\w+", text.lower())
    if len(w) < MIN_WORDS:
        return None
    return np.unique([zlib.crc32(" ".join(w[i:i + SHINGLE]).encode()) for i in range(len(w) - SHINGLE + 1)]).astype(np.uint64)


def minhash(sh, a, b):
    prime = np.uint64(4294967311)
    return np.array([((ai * sh + bi) % prime).min() for ai, bi in zip(a, b)], dtype=np.uint64)


def near_duplicate_pairs(df, column="pre_decision_text"):
    """Pairs of row positions in different year groups whose texts overlap by at least MIN_JACCARD."""
    rng = np.random.default_rng(SEED)
    a = rng.integers(1, 2**31, N_HASH, dtype=np.uint64)
    b = rng.integers(0, 2**31, N_HASH, dtype=np.uint64)
    groups = df["group"].tolist()
    sets, buckets = {}, {}
    rows = N_HASH // BANDS
    for i, text in enumerate(df[column]):
        sh = shingles(text) if groups[i] in GROUPS else None
        if sh is None:
            continue
        sets[i] = sh
        sig = minhash(sh, a, b)
        for k in range(BANDS):
            buckets.setdefault((k, sig[k * rows:(k + 1) * rows].tobytes()), []).append(i)
    seen, out = set(), []
    for members in buckets.values():
        for p, i in enumerate(members):
            for j in members[p + 1:]:
                if groups[i] == groups[j] or (i, j) in seen:
                    continue
                seen.add((i, j))
                inter = len(np.intersect1d(sets[i], sets[j], assume_unique=True))
                jac = inter / (len(sets[i]) + len(sets[j]) - inter)
                if jac >= MIN_JACCARD:
                    out.append((i, j, round(jac, 3)))
    return sorted(out)


def shared_case_refs(df):
    d = df[df["group"].isin(GROUPS)].copy()
    d["ref"] = d["case_ref"].str.upper().str.replace(r"\s+", "", regex=True)
    by_ref = d[d["ref"].ne("")].groupby("ref")["group"].agg(lambda s: sorted(set(s)))
    return {ref: g for ref, g in by_ref.items() if len(g) > 1}


# ----------------------------------------------------------------- dates
def date_counts(df):
    year = pd.to_numeric(df["period_year"], errors="coerce")
    award_year = pd.to_numeric(df["award_date"].str[:4], errors="coerce")
    fy = pd.to_numeric(df["fy_start_from_ref"], errors="coerce")
    return {"year_estimated": int((year.notna() & award_year.isna()).sum()), "no_year": int(year.isna().sum()),
            "award_before_complaint_year": int((award_year < fy).sum())}


# ----------------------------------------------------------------- main
def load():
    df = pd.read_csv(DATA, keep_default_na=False, dtype=str)
    df = df[df["is_health"].eq("True")].reset_index(drop=True)
    df["group"] = df["period_year"].map(group_of_year)
    return df


def main():
    df = load()
    print(f"{len(df)} health awards; by group: {df['group'].value_counts().to_dict()}")

    dev = df[df["group"].isin(["train", "val"]) & is_split(df)]
    rows = []
    for r in dev.itertuples():
        for name, s, e in verdict_hits(r.pre_decision_text):
            rows.append({"text_sha1": r.text_sha1, "group": r.group, "pattern": name, "match_in_context": " " + r.pre_decision_text[max(0, s - 150):e + 150], "real_leak_YN": ""})
    hits = pd.DataFrame(rows, columns=["text_sha1", "group", "pattern", "match_in_context", "real_leak_YN"])
    print(f"\n1. Ruling words (train + validation, {len(dev)} split rows): {hits['text_sha1'].nunique()} awards, {len(hits)} matches")
    print(hits.groupby("pattern")["text_sha1"].nunique().to_string() if len(hits) else "   none")
    if REVIEW.exists():
        print(f"   {REVIEW} already exists, not overwritten")
    elif len(hits):
        REVIEW.parent.mkdir(parents=True, exist_ok=True)
        hits.to_csv(REVIEW, index=False, encoding="utf-8-sig")
        print(f"   for a person to review: {REVIEW}")

    r = length_probe(df)
    print(f"\n2. Length probe (provisional labels): AUROC office only {r['auroc_office']:.3f}, office + length {r['auroc_office_length']:.3f};"
          f" gain {r['gain']:+.3f} [{r['low']:+.3f}, {r['high']:+.3f}], train {r['n_train']}, validation {r['n_val']}"
          f" -> {'length adds nothing (at chance)' if r['at_chance'] else 'LENGTH LEAKS beyond office'}")

    print("\n3. Copies across groups")
    for col in ("pre_decision_text", "full"):
        d = df.assign(full=df["pre_decision_text"] + " " + df["post_decision_text"]) if col == "full" else df
        pairs = near_duplicate_pairs(d, col)
        kinds = pd.Series([" / ".join(sorted((d["group"][i], d["group"][j]))) for i, j, _ in pairs], dtype=object).value_counts().to_dict()
        print(f"   near-copies by {col}: {len(pairs)} pairs {kinds}")
    refs = shared_case_refs(df)
    print(f"   case numbers in more than one group: {len(refs)} {pd.Series([' / '.join(g) for g in refs.values()], dtype=object).value_counts().to_dict()}")

    print(f"\n4. Dates: {date_counts(df)}")


if __name__ == "__main__":
    main()
