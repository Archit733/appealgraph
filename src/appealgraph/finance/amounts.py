"""Deterministic money extraction from Insurance Ombudsman award text (Finance Layer, Phase B).

For one award it finds every money mention in the pre-decision text (facts, claim history) and the
post-decision text (ruling), classifies each mention by the words in its own clause, and then resolves one
value per amount type. A type with more than one distinct value is reported as "ambiguous" with its candidates
kept in the output; it is never silently resolved.

Leakage rule: claimed, already-paid and disputed amounts come from pre-decision text only, so they may be used as
predictors. Awarded, ex-gratia and settlement amounts come from the ruling and are labels only.

No model reads the text. The rules are fixed; change EXTRACTOR_VERSION with any rule change.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

EXTRACTOR_VERSION = "amounts-1.1"

# ----------------------------------------------------------------- money mentions
CURRENCY = r"(?:₹|Rs\.?|INR|Rupees?)"
NUMBER = r"\d{1,3}(?:,\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?"
MAGNITUDE = r"lakhs?|lacs?|crores?"
MONEY_RE = re.compile(
    rf"(?<![A-Za-z])(?:(?P<cur>{CURRENCY})\s*(?P<n1>{NUMBER})\s*(?P<m1>(?:{MAGNITUDE})\b)?"  # Rs 50,000 / Rs 1.5 lakh
    rf"|(?P<n2>{NUMBER})\s*(?P<m2>(?:{MAGNITUDE})\b)?\s*/\s*[-–]"  # 50,000/-
    rf"|(?P<n3>{NUMBER})\s+(?P<m3>(?:{MAGNITUDE})\b))",  # 2 lakh (no currency word)
    re.IGNORECASE,
)
MAGNITUDE_FACTOR = {"lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "crore": 1e7, "crores": 1e7}
MIN_PLAUSIBLE_INR = 100.0  # typos such as "Rs. 13,-" and stray small numbers are not amounts

# ----------------------------------------------------------------- sentences and clauses
ABBREVIATIONS = {"mr", "mrs", "ms", "dr", "shri", "smt", "sh", "no", "nos", "co", "ltd", "rs", "vs", "st", "dist", "ins", "gen"}
_BOUNDARY = re.compile(r"[.!?](?=\s)|\n")
_NEXT_CAPITAL = re.compile(r"\s*([A-Z\[(])")
_LAST_TOKEN = re.compile(r"(\S+)$")
_CLAUSE_SEP = re.compile(r"[,;:]|\b(?:and|but|whereas|while|though|however|whilst)\b", re.IGNORECASE)
_LIST_SEP = re.compile(r"[,;:]")  # commas only: lets "bills of X and Y" pass "and" when looking back for a class
# Complaint or case references such as GI-476/2011-2012, G-63/11/20/12-13, GI/341/NIA/11, and dotted
# references such as "G 11.012.0145". The dotted form needs a letter prefix and the 3-3 digit shape, so dates
# (13.5.2004, 28.09.2007) never match. Dotted references are keyed on their digits (see _ref_key).
CASE_REF_RE = re.compile(
    r"\b[A-Z]{1,4}[-/]\s?\d{1,6}(?:[/-]\d{1,4})*\b"
    r"|\b[A-Z]{1,4}\s?\d{1,3}\.\d{3}\.\d{3,5}\b"
)
DOTTED_REF_RE = re.compile(r"\b[A-Z]{1,4}\s?(\d{1,3}\.\d{3}\.\d{3,5})\b")

# ----------------------------------------------------------------- classes
# Checked in this order within a clause; the first match wins.
IGNORE_RE = re.compile(
    r"sum insured|sum assured|premium|policy (?:limit|cover|amount|for|of)|cover(?:age|ed)? (?:of|up to|upto)|"
    r"limit(?:ed)? to|room rent|per day|per room|deductible|co-?pay|capped|\bcap of|maximum|sub-?limit|policy period",
    re.IGNORECASE,
)
# "ex-gratia", "ex gratia", "ex- gratia", "ex -gratia", "exgratia": any spacing or one hyphen around the gap.
EX_GRATIA_RE = re.compile(r"\bex\s*-?\s*gratia|goodwill|as a gesture|out of compassion|humanitarian", re.IGNORECASE)
# Interest wording. Interest is a separate award component and is never added to the principal (flagged only).
INTEREST_RE = re.compile(r"\binterest\b|per annum|\bp\.a\.|\bper cent per\b", re.IGNORECASE)
OFFER_RE = re.compile(
    r"\boffer(?:ed|s|ing)?\b|willing to pay|ready to pay|agreed to pay|proposed to pay|prepared to pay|\btender", re.IGNORECASE)
AWARD_RE = re.compile(
    r"direct(?:ed|s|ing)?\b.{0,80}?\b(?:pay|reimburse|refund|release|settle|credit|disburse|confirm)|"
    r"\bshall (?:be )?paid\b|\bto pay\b|\bto reimburse\b|\breimburse\b|\brefund|\bpayable\b|\bawarded\b|"
    r"\bordered to pay|\bliable to pay|\bpay (?:the|an|a) (?:complainant|insured|claimant|sum|amount)|"
    r"\bconfirm(?:ation)? (?:of )?(?:the )?release|\bmade payment of\b|\bbe made payment\b|"
    r"\bshould pay\b|\bin favou?r of (?:the )?(?:complainant|insured)",
    re.IGNORECASE,
)
POST_PAYMENT_RE = re.compile(r"\bpayment of\b|\bto be paid\b|\bbe paid\b", re.IGNORECASE)  # only inside the ruling
PAY_VERB_RE = re.compile(r"\bpay|reimburse|refund", re.IGNORECASE)
SETTLE_RE = re.compile(r"\bsettle(?:d|ment)?\b|compromise|full and final", re.IGNORECASE)
PAID_RE = re.compile(r"\bpaid\b|\bhas been paid|\bdisbursed|\bpaid out", re.IGNORECASE)
DISPUTE_RE = re.compile(
    r"disallow|repudiat|\brejected\b|\bdeduct|disputed|\bbalance\b|not (?:paid|payable|admissible|allowed|reimbursed|admitted)|"
    r"\bshort\b|withheld|\bunpaid\b|\bexcess\b|\bdifference\b|\bremaining\b|outstanding",
    re.IGNORECASE,
)
ASSESSED_RE = re.compile(
    r"assess|admissible|admitted|approved|sanctioned|\breply|replied|informed|\bstated\b|mention|worked out|calculated|"
    r"reduced to|restricted to|found to be",
    re.IGNORECASE,
)
CLAIM_STRONG_RE = re.compile(r"\bclaimed\b|\bclaim (?:of|for)\b|\blodged\b", re.IGNORECASE)  # the complainant's claim
CLAIM_RE = re.compile(r"\bclaim|\bincurred|\bexpenditure|\bexpenses\b|reimbursement of", re.IGNORECASE)  # claim history
BILL_RE = re.compile(r"\bbills?\b|\binvoices?\b|\breceipts?\b|\bcharges?\b", re.IGNORECASE)
PERCENT_RE = re.compile(r"(\d{1,3}(?:\.\d+)?)\s*(?:%|per\s?cent|percent)", re.IGNORECASE)

STRONG_RULES = [("award", AWARD_RE), ("offer", OFFER_RE), ("settle", SETTLE_RE), ("paid", PAID_RE), ("disputed", DISPUTE_RE)]
WEAK_RULES = [("assessed", ASSESSED_RE), ("claim", CLAIM_STRONG_RE), ("claim_generic", CLAIM_RE), ("bill", BILL_RE)]


@dataclass(frozen=True)
class Mention:
    value: float
    start: int  # offsets inside the sentence it was found in
    end: int
    form: str  # e.g. "currency", "currency+lakh", "slash", "bare+crore"


def find_mentions(text: str) -> list[Mention]:
    """Plausible money mentions in text, with values in INR. Offsets are relative to the text passed in."""
    out = []
    for m in MONEY_RE.finditer(text):
        if m.group("n1") is not None:
            num, mag, kind = m.group("n1"), m.group("m1"), "currency"
        elif m.group("n2") is not None:
            num, mag, kind = m.group("n2"), m.group("m2"), "slash"
        else:
            num, mag, kind = m.group("n3"), m.group("m3"), "bare"
        value = round(float(num.replace(",", "")) * MAGNITUDE_FACTOR.get((mag or "").lower(), 1.0), 2)
        if value < MIN_PLAUSIBLE_INR:
            continue
        form = kind + (f"+{mag.lower()}" if mag else "")
        out.append(Mention(value=value, start=m.start(), end=m.end(), form=form))
    return out


def sentence_spans(text: str) -> list[tuple[int, int]]:
    """Sentence boundaries: a full stop followed by a capital, or a line break. Full stops after abbreviations
    (Rs., Mr., No.) do not end a sentence."""
    spans, start = [], 0
    for m in _BOUNDARY.finditer(text):
        if m.group() == "\n":
            spans.append((start, m.start()))
            start = m.end()
            continue
        if not _NEXT_CAPITAL.match(text, m.end()):
            continue
        token = _LAST_TOKEN.search(text[start:m.start()])
        if token and token.group(1).lower().strip(".") in ABBREVIATIONS:
            continue
        spans.append((start, m.end()))
        start = m.end()
    if start < len(text):
        spans.append((start, len(text)))
    return [(a, b) for a, b in spans if text[a:b].strip()]


def _clause_before(sentence: str, pos: int, sep_re=_CLAUSE_SEP) -> str:
    cut = 0
    for sep in sep_re.finditer(sentence, 0, pos):
        cut = sep.end()
    return sentence[max(cut, pos - 150):pos]


def _clause_after(sentence: str, pos: int) -> str:
    sep = _CLAUSE_SEP.search(sentence, pos)
    stop = sep.start() if sep else len(sentence)
    return sentence[pos:min(stop, pos + 80)]


def _nearest(text: str, rules, from_end: bool):
    """The rule whose keyword sits closest to the amount (the end of `before`, or the start of `after`).
    Ties go to the earlier rule in the list. Returns (class, matched keyword) or None."""
    best = None
    for idx, (name, pattern) in enumerate(rules):
        for m in pattern.finditer(text):
            key = (m.end() if from_end else -m.start(), -idx)
            if best is None or key > best[0]:
                best = (key, name, m.group())
    return (best[1], best[2]) if best else None


def classify_detail(before: str, after: str, sentence: str, side: str, lookback: str = "") -> tuple[str, str]:
    """(class, keyword) for one amount. Classes: ignore, offer, ex_gratia, award, settle, paid, disputed,
    assessed, claim, bill, unclassified.

    Order: the words just before the amount (strong, then weak); then the words just after it (strong); then, as
    a last resort, the weak words earlier in the same comma-clause ("bills of X and Y" gives Y the bill class).
    """
    if IGNORE_RE.search(before) or IGNORE_RE.search(after):
        return "ignore", "limit/premium wording"
    ex = EX_GRATIA_RE.search(before) or EX_GRATIA_RE.search(after)
    if ex:
        return ("offer" if side == "pre" else "ex_gratia"), ex.group()
    hit = None
    if side == "post":  # in the ruling, a directive wording around the amount wins over other words in the clause
        directive = AWARD_RE.search(before) or POST_PAYMENT_RE.search(before)
        if directive:
            hit = ("award", directive.group())
    if hit is None:
        hit = _nearest(before, STRONG_RULES[1:], True) or _nearest(before, WEAK_RULES, True) or _nearest(after, STRONG_RULES[1:], False)
    if hit is None and lookback:
        hit = _nearest(lookback, WEAK_RULES, True)
    if hit is None:
        return "unclassified", ""
    cls, kw = hit
    if cls == "settle" and side == "pre":
        # Facts say the insurer "settled" a sum: that is a payment. A noun "settlement" is claim-history wording.
        cls = "paid" if kw.lower() == "settled" else "claim_generic"
    if cls == "award" and OFFER_RE.search(sentence) and not PAY_VERB_RE.search(before):
        # Releasing a sum the insurer already offered is not a new award.
        return "offer", kw
    return cls, kw


@dataclass(frozen=True)
class Found:
    value: float
    side: str  # "pre" or "post"
    cls: str
    form: str
    kw: str  # the keyword that decided the class (generic vocabulary, for audit)
    evidence: str  # short window of award text; kept only in the local finance CSV
    own_cited: bool = True  # the sentence cites this award's own complaint number


def _ref_key(ref) -> str:
    """The number that identifies a complaint, e.g. 476 for GI-476/2011-2012. Letters and year parts are ignored.
    A dotted reference keeps its full digit shape (11.012.0145), because its first digit group is not unique."""
    text = str(ref or "")
    dotted = DOTTED_REF_RE.search(text)
    if dotted:
        return dotted.group(1)
    m = re.search(r"\d+", text)
    return m.group() if m else ""


def classify_side(text: str, side: str, own_ref: str):
    """Classify each mention on one side of an award.

    An amount belongs to another complaint when the nearest complaint reference before it (in the same sentence)
    is not this award's own. Amounts with no reference before them count as other-complaint only if the sentence
    cites a different complaint. Such amounts are counted, not used.

    Returns (found, other_case_count, percents, ref_keys). percents holds (value, own_cited) pairs.
    ref_keys is every complaint number cited on this side.
    """
    own = _ref_key(own_ref)
    found, other_case, percents, ref_keys = [], 0, [], set()
    for a, b in sentence_spans(text):
        sentence = text[a:b]
        refs = [(m.start(), _ref_key(m.group())) for m in CASE_REF_RE.finditer(sentence)]
        ref_keys.update(key for _, key in refs)
        own_cited = own != "" and any(key == own for _, key in refs)
        sentence_cross = any(key != own for _, key in refs) if own else bool(refs)
        for m in find_mentions(sentence):
            prior = [key for pos, key in refs if pos < m.start]
            if prior:
                cross = (prior[-1] != own) if own else True
            else:
                cross = sentence_cross
            if cross:
                other_case += 1
                continue
            before = _clause_before(sentence, m.start)
            after = _clause_after(sentence, m.end)
            lookback = _clause_before(sentence, m.start, _LIST_SEP)
            cls, kw = classify_detail(before, after, sentence, side, lookback)
            if cls in ("award", "unclassified") and IGNORE_RE.search(sentence):
                cls, kw = "ignore", "limit/premium wording in sentence"
            if cls == "ignore":
                continue
            evidence = sentence[max(0, m.start - 100):m.end + 60].strip()
            found.append(Found(value=m.value, side=side, cls=cls, form=m.form, kw=kw, evidence=evidence, own_cited=own_cited))
        if side == "post" and AWARD_RE.search(sentence):
            for p in PERCENT_RE.finditer(sentence):
                # "8% interest from the date of repudiation" is interest, not a share of the award.
                if INTEREST_RE.search(sentence[p.end():p.end() + 60]) or INTEREST_RE.search(sentence[max(0, p.start() - 30):p.start()]):
                    continue
                percents.append((float(p.group(1)), own_cited))
    return found, other_case, percents, ref_keys - {""}


def _resolve(values):
    """(value, status, distinct_values): found if one distinct value, ambiguous if several, missing if none."""
    distinct = sorted(set(values))
    if not distinct:
        return None, "missing", []
    if len(distinct) == 1:
        return distinct[0], "found", distinct
    return None, "ambiguous", distinct


def _evidence_for(found, value, cls_names, sides):
    if value is None:
        return ""
    for f in found:
        if f.cls in cls_names and f.side in sides and f.value == value:
            return f.evidence
    return ""


def extract_award(row: dict) -> dict:
    """Resolve the amounts for one award.

    row needs: text_sha1, award_id, case_ref, outcome_true, pre_decision_text, post_decision_text.
    Returns one flat dict, ready to write as a CSV row. Missing amounts are None, never zero. A dismissed complaint
    with no directive has no awarded amount: awarded_inr stays blank and awarded_source says "dismissed_no_directive".
    That is "no monetary award", which is not the same as a confirmed zero (no rule emits a confirmed zero).
    """
    own = _ref_key(row.get("case_ref", ""))
    outcome = str(row.get("outcome_true", "") or "").strip().upper()
    pre = str(row.get("pre_decision_text", "") or "")
    post = str(row.get("post_decision_text", "") or "")

    pre_found, pre_other, _, pre_refs = classify_side(pre, "pre", own)
    post_found, post_other, post_percents, post_refs = classify_side(post, "post", own)
    # Complaint numbers anywhere in the record. Two or more distinct numbers: the record covers more than one complaint.
    record_refs = pre_refs | post_refs
    multiple_refs = len(record_refs) > 1
    # A ruling that covers other complaints too: only sentences that cite this complaint can give directive or
    # percentage amounts. With no own number known, several complaint numbers in the record means there is no
    # boundary, so the same rule applies. Ex-gratia from an uncited sentence is kept and flagged.
    multi = bool(post_refs - {own}) if own else multiple_refs
    if multi:
        post_found = [f for f in post_found if f.own_cited or f.cls == "ex_gratia"]
        post_percents = [(v, c) for v, c in post_percents if c]
    unlinked_ex_gratia = multiple_refs and any(f.cls == "ex_gratia" and not f.own_cited for f in post_found)
    percents = [v for v, _ in post_percents]
    interest_directed = any(INTEREST_RE.search(post[a:b]) and AWARD_RE.search(post[a:b]) for a, b in sentence_spans(post))
    found = pre_found + post_found
    other_case = pre_other + post_other

    def values(classes, sides=("pre", "post")):
        return [f.value for f in found if f.cls in classes and f.side in sides]

    # Claimed: the complainant's own claim wording wins over generic claim-history words.
    claim_vals = values({"claim"}, ("pre",)) or values({"claim_generic"}, ("pre",))
    claimed, claimed_st, _ = _resolve(claim_vals)
    paid, paid_st, _ = _resolve(values({"paid"}, ("pre",)))
    stated_dispute, dispute_st, _ = _resolve(values({"disputed"}, ("pre",)))
    awarded, awarded_st, _ = _resolve(values({"award"}, ("post",)))
    ex_gratia, ex_st, _ = _resolve(values({"ex_gratia"}))
    offered, _, _ = _resolve(values({"offer"}))
    settlement, settle_st, _ = _resolve(values({"settle"}))

    review = []

    # Disputed: stated disallowed or balance amount; otherwise claimed minus already paid when both are clear.
    arith = (claimed - paid) if (claimed is not None and paid is not None and claimed > paid) else None
    disputed, disputed_method = None, "missing"
    if dispute_st == "found":
        disputed, disputed_method = stated_dispute, "stated"
        if arith is not None and abs(arith - stated_dispute) > 1:
            review.append("disputed_vs_claim_minus_paid")
    elif arith is not None:
        disputed, disputed_method = arith, "arithmetic"
        if dispute_st == "ambiguous":
            review.append("disputed_stated_ambiguous")
    elif dispute_st == "ambiguous":
        review.append("disputed_ambiguous")

    # Awarded: the ruling's directive. A dismissed complaint with no directive is "no monetary award": the amount stays
    # blank. The inference is blocked when the record covers several complaints (dismissing one must not imply that
    # another got nothing), when the ruling is multi-complaint, or when it gives an ex-gratia or settlement sum.
    awarded_out, awarded_source = None, ""
    no_monetary_award = False
    if awarded_st == "found":
        awarded_out, awarded_source = awarded, "directive"
    elif (outcome == "DISMISSED" and post.strip() and awarded_st == "missing" and not multiple_refs and not multi
          and ex_st == "missing" and settle_st == "missing"):
        no_monetary_award = True
        awarded_source = "dismissed_no_directive"
    if awarded_st == "ambiguous":
        review.append("awarded_ambiguous")
    percent = percents[0] if percents else None
    if awarded_out is None and percent is not None:
        review.append("percentage_award_only")
    if awarded_out is None and awarded_st == "missing" and outcome in ("ALLOWED", "PARTLY_ALLOWED") and percent is None:
        review.append("allowed_without_amount")
    if multi:
        review.append("ruling_covers_other_complaints")
    if multiple_refs:
        review.append("multiple_complaint_refs")
    if unlinked_ex_gratia:
        review.append("ex_gratia_unlinked_to_complaint")
    if interest_directed:
        review.append("interest_directed_not_extracted")
    if awarded_out is None and other_case:
        review.append("other_complaint_refs_in_ruling")
    if claimed_st == "ambiguous":
        review.append("claimed_ambiguous")
    if paid_st == "ambiguous":
        review.append("paid_ambiguous")
    if awarded_out:
        if arith is not None and abs(awarded_out - arith) > 1:
            review.append("awarded_vs_claim_minus_paid")
        if disputed is not None and awarded_out > disputed + 1:
            review.append("awarded_exceeds_disputed")
        if any(f.cls == "unclassified" and f.side == "post" and f.value != awarded_out for f in found):
            review.append("competing_amounts_in_ruling")

    # Status: ambiguous if a core amount is ambiguous; complete if awarded and disputed are both known.
    disputed_status = "found" if disputed is not None else dispute_st
    awarded_status = "found" if awarded_out is not None else ("no_award" if no_monetary_award else awarded_st)
    core = [claimed_st, disputed_status, awarded_status]
    if "ambiguous" in core:
        status = "ambiguous"
    elif awarded_status in ("found", "no_award") and disputed is not None:
        status = "complete"
    elif "found" in core or "no_award" in core:
        status = "partial"
    else:
        status = "missing"

    review = sorted(set(review))
    confidence = "low" if review else ("high" if status == "complete" else "medium")

    amounts = {"claimed_inr": claimed, "already_paid_inr": paid, "disputed_inr": disputed, "awarded_inr": awarded_out,
               "insurer_offered_inr": offered, "ex_gratia_inr": ex_gratia, "settlement_inr": settlement}
    evidence = {
        "claimed_inr": _evidence_for(found, claimed, {"claim"}, {"pre"}),
        "already_paid_inr": _evidence_for(found, paid, {"paid"}, {"pre"}),
        "disputed_inr": _evidence_for(found, disputed, {"disputed"}, {"pre"}) if disputed_method == "stated" else "",
        "awarded_inr": _evidence_for(found, awarded_out, {"award"}, {"post"}),
        "insurer_offered_inr": _evidence_for(found, offered, {"offer"}, {"pre", "post"}),
        "ex_gratia_inr": _evidence_for(found, ex_gratia, {"ex_gratia"}, {"post"}),
        "settlement_inr": _evidence_for(found, settlement, {"settle"}, {"pre", "post"}),
    }
    sources = {
        "claimed_inr": "pre:claim" if claimed is not None else "",
        "already_paid_inr": "pre:paid" if paid is not None else "",
        "disputed_inr": disputed_method if disputed is not None else "",
        "awarded_inr": awarded_source,
        "insurer_offered_inr": "offer" if offered is not None else "",
        "ex_gratia_inr": "post:ex_gratia" if ex_gratia is not None else "",
        "settlement_inr": "settle" if settlement is not None else "",
    }
    candidates = [{"side": f.side, "class": f.cls, "value": f.value, "form": f.form, "kw": f.kw} for f in found]
    return {
        "text_sha1": row.get("text_sha1", ""),
        "award_id": row.get("award_id", ""),
        **{k: ("" if v is None else round(float(v), 2)) for k, v in amounts.items()},
        "disputed_method": disputed_method,
        "awarded_source": awarded_source,
        "awarded_percent": "" if percent is None else percent,
        "amount_status": status,
        "amount_confidence": confidence,
        "review_required": bool(review),
        "review_reasons": ";".join(review),
        "field_status": json.dumps({"claimed": claimed_st, "already_paid": paid_st, "disputed": disputed_status,
                                    "awarded": awarded_status}, sort_keys=True),
        "field_sources": json.dumps({k: v for k, v in sources.items() if v}, sort_keys=True),
        "amount_evidence": json.dumps({k: v for k, v in evidence.items() if v}, ensure_ascii=False),
        "candidates": json.dumps(candidates, ensure_ascii=False),
        "units_seen": ";".join(sorted({f.form for f in found})),
        "other_case_mentions": other_case,
        "parser_version": EXTRACTOR_VERSION,
    }
