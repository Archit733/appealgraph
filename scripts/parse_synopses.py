"""
Parser v3.2 for Insurance Ombudsman award books (cioins.co.in/GIC/...).

Usage:
    python3 parse_synopses.py              # data/raw/*.pdf (text cached in data/text_cache/) -> data/awards_v3.csv
    python3 parse_synopses.py --sample     # also writes data/audit_sample.csv (100 random health rows to hand-check)

Handles the layouts seen in the real books:
  * "Name V/s Insurer Co. Ltd."             (one line, Ahmedabad style)
  * "Name" / "Vs" / "Insurer Co. Ltd."      (three lines, most other offices)
  * "In the matter of Name" / "Vs Insurer"  (two lines, Delhi)
Case refs: "Case No.", "Complaint No.", "Complaint Ref No.", "Award No.".
Dates:     "Award dated 4th April 2012", "Award Dated : 27-12-2006", "Order dated: 8.12.06", "Date of Award : 12/04/2017".

Every *_guess column is a heuristic. Hand-check the audit sample before using any of them as labels.
"""

import hashlib
import re
import sys
from pathlib import Path

import pandas as pd

RAW = Path("data/raw")
CACHE = Path("data/text_cache")
OUT = Path("data/awards_v3.csv")

# ----------------------------------------------------------------- patterns
VS = r"(?:V/?[sS]\.?|vs\.?|VS\.?|versus|Versus)"
PARTY = re.compile(rf"^(?:Complainant\s*:\s*)?(?:In\s+the\s+matter\s+of\s+)?(?:(?:In\s+)?Case\s+of\s*:?\s*-?\s*)?(?P<complainant>.{{3,90}}?)\s+{VS}\s+(?P<insurer>.*?(?:Ltd|Limited|Co|Company|Corporation|Insurance)\b\.?,?)\s*$")
COMPLAINT_REF = re.compile(r"(?:Case\s*No|Complain(?:t|ant)\s*(?:Ref\.?\s*)?No|REF\s*:?\s*NO)\.?\s*[:.]?\s*([A-Z0-9][A-Za-z0-9/.\-]+)", re.I)
AWARD_NO = re.compile(r"Award\s*No\.?\s*[:.]?\s*([A-Z0-9][A-Za-z0-9/.\-]+)", re.I)
VS_ONLY = re.compile(rf"^{VS}\s*$")
VS_LEAD = re.compile(rf"^{VS}\s+\S")
CASE_LINE = re.compile(r"(?:Case\s*No|Complain(?:t|ant)\s*(?:Ref\.?\s*)?No|REF\s*:?\s*NO|Award\s*No)\.?\s*[:.]?\s*([A-Z0-9][A-Za-z0-9/.\-]+)", re.I)
OFFICES = ["AHMEDABAD", "BENGALURU", "BANGALORE", "BHOPAL", "BHUBANESWAR", "CHANDIGARH", "CHENNAI", "DELHI", "GUWAHATI",
           "HYDERABAD", "JAIPUR", "KOCHI", "ERNAKULAM", "KOLKATA", "LUCKNOW", "MUMBAI", "NOIDA", "PATNA", "PUNE"]
OFFICE_HDR = re.compile(r"\b(" + "|".join(OFFICES) + r")\b", re.I)
REF_CODES = {"AHD": "AHMEDABAD", "BNG": "BENGALURU", "BLR": "BENGALURU", "BHP": "BHOPAL", "BBS": "BHUBANESWAR", "BHU": "BHUBANESWAR",
             "CHD": "CHANDIGARH", "CHN": "CHENNAI", "DEL": "DELHI", "GUW": "GUWAHATI", "HYD": "HYDERABAD", "JPR": "JAIPUR",
             "KCH": "KOCHI", "KOC": "KOCHI", "ERN": "KOCHI", "KOL": "KOLKATA", "LKO": "LUCKNOW", "LUC": "LUCKNOW",
             "MUM": "MUMBAI", "NOI": "NOIDA", "PAT": "PATNA", "PUN": "PUNE"}
CANON_OFFICE = {"BANGALORE": "BENGALURU", "ERNAKULAM": "KOCHI"}

MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}
DATE_RE = re.compile(r"(?:(?:Aw(?:ar|ra)d|Order)\s+(?:date[d]?|passed\s+on)|Date\s+of\s+(?:Aw(?:ar|ra)d|Order))\s*:?\s*(\d{1,2})(?:st|nd|rd|th)?[\s.\-/]+([A-Za-z]{3,9}|\d{1,2})[\s,.\-/]+(\d{2,4})", re.I)

AMT = r"(?:Rs\.?|INR|₹)\s*([0-9][0-9,]*(?:\.\d+)?)"
CLAIMED_RE = re.compile(r"(?:claim(?:ed)?\s+(?:amount(?:ing)?\s+)?(?:for|of|to)|claim\s+bill\s+for|incurred\s+(?:an?\s+)?(?:total\s+)?(?:expense|expenditure)s?\s+(?:of)?|expenses?\s+of|relief\s+of|reimbursement\s+of[^.]{0,40}?|lodged\s+(?:a\s+)?claim\s+for)\s*" + AMT, re.I)
AWARDED_RE = re.compile(r"(?:pay(?:ment\s+of)?|awarded|allowed\s+an\s+amount\s+of|ex[\s-]?gratia(?:\s+payment)?\s+of|amount\s+of)\s*" + AMT, re.I)

INSURERS = [
    ("new india", "New India Assurance"), ("united india", "United India Insurance"), ("united ins", "United India Insurance"),
    ("national ins", "National Insurance"), ("oriental", "Oriental Insurance"), ("star heal", "Star Health"),
    ("reliance", "Reliance General"), ("icici", "ICICI Lombard"), ("bajaj", "Bajaj Allianz"), ("hdfc", "HDFC Ergo"),
    ("tata aig", "Tata AIG"), ("iffco", "Iffco-Tokio"), ("royal sundaram", "Royal Sundaram"), ("apollo munich", "Apollo Munich"),
    ("max bupa", "Max Bupa"), ("niva bupa", "Niva Bupa"), ("religare", "Religare/Care"), ("care health", "Religare/Care"),
    ("cholamandalam", "Cholamandalam MS"), ("future generali", "Future Generali"), ("sbi gen", "SBI General"),
    ("universal sompo", "Universal Sompo"), ("l&t", "L&T General"), ("l & t", "L&T General"), ("liberty", "Liberty General"),
    ("bharti axa", "Bharti AXA"), ("aditya birla", "Aditya Birla Health"), ("cigna", "Cigna TTK / ManipalCigna"),
    ("kotak", "Kotak General"), ("magma", "Magma HDI"), ("raheja", "Raheja QBE"), ("shriram", "Shriram General"),
    ("life insurance corp", "LIC"),
]

# Outcome rules: checked on the last sentences first, first match wins.
OUTCOME_RULES = [
    ("NON_ENTERTAINABLE", r"not\s+entertainable|non[\s-]?entertainable|outside\s+the\s+(?:scope|jurisdiction)|(?:did\s+not|does\s+not|no)\s+(?:have\s+any\s+)?jurisdiction|approach(?:ing)?\s+(?:the\s+)?appropriate\s+judicial"),
    ("CLOSED_NO_AWARD", r"without\s+passing\s+any\s+(?:quantitative\s+)?award|withdrawn|settled\s+(?:the\s+claim\s+)?(?:during|before)|no\s+further\s+(?:action|intervention)"),
    ("PARTLY_ALLOWED", r"partly|partially|\bin\s+part\b|ex[\s-]?gratia|\b50\s*%|percent(?:age)?\s+of\s+the\s+claim|full\s+and\s+final\s+settlement\s+of|neurology\s+portion|disallowed\s+other\s+items"),
    ("REMANDED", r"decide\s+the\s+claim\s+on\s+merit|review\s+the\s+claim|reconsider|specialist\s+doctor|fresh\s+complaint|clarification\s+from|re-?examine"),
    ("ALLOWED", r"complaint\s+(?:is\s+|was\s+|stands\s+)?(?:allowed|admitted)|complain(?:t|ant)\s+(?:is|was)\s+admitted\s+and|complaint\s+succeeds|(?:is|are|was|were)\s+(?:hereby\s+)?directed\s+to\s+(?:pay|settle|process|admit|reimburse|make|remove)"
                r"|direct(?:ion)?\s+(?:was\s+|is\s+)?(?:given\s+)?(?:o|to)\s+the\s+(?:insurer|insurance\s+company|respondent)|I\s+direct|ordered\s+(?:that|to)|award\s+is\s+passed|insurer\s+is\s+directed"
                r"|not\s+justified\s+in\s+(?:repudiating|rejecting)|(?:rejection|repudiation|decision|contention|arguments?)[^.]{0,90}?(?:is|was|were|are)\s+not\s+(?:tenable|sustainable|justified|justifiable|in\s+order|acceptable)"
                r"|Decision\s*:\s*(?:to\s+)?(?:pay|admit|settle|release|consider|reword|process|reimburse)|benefit\s+of\s+(?:the\s+)?doubt\s+(?:goes|ought\s+to\s+have\s+gone)|should\s+be\s+paid|entitled\s+(?:for|to)\s+(?:the\s+)?(?:relief|claim)|liable\s+to\s+pay|condoned\s+the\s+delay|advised\s+to\s+settle|allowed\s+to\s+be\s+paid|directed\s+to[^.]{0,80}?settle"),
    ("DISMISSED", r"dismiss|fail(?:s|ed)?\s+to\s+succeed|correctly\s+(?:rejected|repudiated)|complaint\s+fails|no\s+(?:merit|relief|interference)|justified\s+in\s+(?:repudiating|rejecting)|cannot\s+be\s+faulted"
                  r"|(?:rejection|repudiation|decision)[^.]{0,90}?(?:is|was)\s+(?:sustainable|in\s+order|proper|correct|reasonable|fair\s+and\s+justified|justified|valid)"
                  r"|(?:decision|repudiation|stand)[^.]{0,40}?upheld|upheld|(?:does|do)\s+not\s+find\s+any\s+(?:\w+\s+)?(?:reason|ground)|not\s+(?:tenable|sustainable|maintainable)"
                  r"|decision\s+to\s+be\s+proper|agree(?:d)?\s+with\s+the\s+(?:views|decision)\s+of|constrained\s+to\s+agree|not\s+entitled|not\s+liable|unable\s+to\s+(?:agree|condone)|could\s+not\s+be\s+(?:allowed|entertained)|not\s+inclined\s+to\s+adjudicate|requires?\s+no\s+intervention|justified\s+in\s+(?:the\s+)?repudiation|should\s+not\s+be\s+held\s+responsible|seek\s+relief"),
]

REASON_RULES = [
    ("MISREP", r"non[\s-]?disclosure|suppress(?:ion|ed)|misrepresent|conceal|material\s+fact|fraud|fabricat|forged|fake\s+(?:policy|certificate)|false\s+(?:document|bill|claim)|utmost\s+good\s+faith"),
    ("WAIT", r"waiting\s+period|first\s+(?:year|30\s+days|thirty\s+days)\s+(?:of\s+the\s+policy|exclusion)?|(?:two|2|three|3|four|4)\s+years?\s+(?:exclusion|waiting)|(?:exclusion\s+)?clause\s+(?:no\.?\s*)?4\.[23]\b|excl\.?\s+(?:clause\s+)?4\.[23]\b"),
    ("PED", r"pre[\s-]?existing|pre[\s-]?existence|\bped\b|(?:exclusion\s+)?clause\s+(?:no\.?\s*)?4\.1\b|excl\.?\s+(?:clause\s+)?4\.1\b"),
    ("HOSP", r"(?:did\s+not|does\s+not|not)\s+(?:warrant|requir\w*)\s+(?:admission|hospitali[sz]ation)|hospitali[sz]ation\s+(?:was\s+)?not\s+(?:warranted|necessary|required|justified)|\bopd\b|out[\s-]?patient|domiciliary|less\s+than\s+24\s+hours"
             r"|(?:investigation|evaluation|diagnostic|observation)\s+purpose|routine\s+examination|(?:clause\s+)?4\.(?:8|10)\b|active\s+line\s+of\s+treatment"),
    ("DOCS", r"late\s+(?:intimation|submission)|delay(?:ed)?\s+(?:in\s+)?(?:intimation|submission|lodging|filing)|belated|(?:conditions?|clauses?)\s+(?:no\.?\s*)?5\.[34]\b|documents?\s+(?:were\s+)?not\s+(?:submitted|furnished|produced)|non[\s-]?submission|time[\s-]?barred|original\s+(?:claim\s+)?(?:file|bills?)"),
    ("ROOM", r"room\s+rent|proportionate\s+deduction|room\s+category"),
    ("RNC", r"reasonable\s+and\s+(?:customary|necessary)|customary\s+charges|exorbitant|excess\s+(?:charges|amount)|package\s+(?:rate|amount|charges)|capping|sub[\s-]?limit|on\s+(?:the\s+)?higher\s+side|short\s+settlement|partially\s+settled|settled\s+(?:the\s+claim\s+)?(?:only\s+)?for\s+Rs"),
    ("NONPAY", r"non[\s-]?payable|consumables?|non[\s-]?medical\s+(?:items|expenses)|toiletr"),
    ("EXCL", r"congenital|cosmetic|plastic\s+surgery|maternity|pregnan|delivery|infertil|dental|spectacle|contact\s+lens|refractive|lasik|hearing\s+aid|ayurved|homeopath|naturopath|alcohol|drug\s+abuse|\bhiv\b|\baids\b|experimental|unproven|obesity|bariatric|self[\s-]?inflicted|general\s+debility|exclusion\s+clause"),
    ("COVERAGE", r"not\s+covered\s+under\s+the\s+policy|policy\s+(?:was\s+)?cancel|break\s+in\s+(?:the\s+)?(?:policy|insurance)|premium\s+(?:was\s+)?not\s+received|not\s+in\s+(?:the\s+)?list|definition\s+of\s+hospital|15\s+bed|not\s+in\s+conformity"),
]

HEADER_LIKE = re.compile(r"^(?:Case\s*No|Complain(?:t|ant)\s*(?:Ref\.?\s*)?No|Award\s*No|REF|Pol(?:icy)?\.?\s*No|Date\s+of\s+(?:Award|Order)|(?:Award|Order)\s+dated|Group\s*:|Individual\s*:|In\s+the\s+matter\s+of\s*$|(?:Repudiation|Partial\s+(?:repudiation|settlement)|Non[\s-]?settlement|Delay)\s+(?:of|in)\b[^.]{0,60}$|.*\bOMBUDSMAN\b|.*\bCentre\b\s*$|Award\s+Date|Award\s+passed\s+on|[$*_\-= ]{5,}$)", re.I)
DATED_END = re.compile(r"\bDated\s*:?\s*(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", re.I)
HEALTH_RE = re.compile(r"mediclaim|medi\s+claim|hospital|surgery|treatment|health|tpa|discharge", re.I)
SECTION_CUT = re.compile(r"(?:^|\n)\s*(?:DECISION|Decision|Held|HELD|Observations?\s+and\s+conclusions?|Result\s+of\s+hearing)\b\s*:?", re.M)
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")
DECISION_CUE = re.compile(r"\b(?:Forum|Ombudsman|this\s+office|undersigned|In\s+the\s+result|In\s+view\s+of|Hence|Therefore|Accordingly|held\s+that|observed\s+that|it\s+(?:is|was)\s+(?:seen|noted|observed|clear|felt|evident)|I\s+(?:find|hold|am|direct|have\s+considered)|we\s+(?:were|do|agreed|condoned|proposed)|directed|dismiss|allowed|upheld|In\s+(?:the\s+)?light\s+of|In\s+the\s+facts\s+and\s+circumstances|Analysis\s+of\s+the\s+case)\b", re.I)

# Phrases only the ombudsman's own reasoning uses. Weak words (Hence, Therefore, In view of) are left out: the facts use them too.
OMBUDSMAN = r"(?:the\s+)?(?:Forum|Ombudsman|this\s+office|undersigned)"
STRONG_CUE = re.compile(
    rf"\b{OMBUDSMAN}\s+(?:has\s+|had\s+)?(?:heard|observed|held|found|finds|noted|notes|perused|considered|examined|went\s+through|gone\s+through|opined|felt|feels|concluded|is\s+of\s+the\s+(?:view|opinion))\b"
    r"|\bI\s+(?:find|hold|direct|have\s+(?:considered|gone|perused|heard)|am\s+of\s+the)\b|\bIn\s+the\s+result\b"
    r"|\b(?:during|at)\s+the\s+(?:personal\s+)?hearing\b|\bcomplaint\s+(?:is|was|stands)\s+(?:hereby\s+)?(?:allowed|dismissed)\b", re.I)


# ----------------------------------------------------------------- helpers
def pdf_text(path):
    CACHE.mkdir(parents=True, exist_ok=True)
    cache = CACHE / (path.stem + ".txt")
    if cache.exists():
        return cache.read_text()
    import pdfplumber
    with pdfplumber.open(path) as pdf:
        t = "\n".join((p.extract_text() or "") for p in pdf.pages)
    cache.write_text(t)
    return t


def norm(s):
    return re.sub(r"\s+", " ", s or "").strip()


def canon_insurer(raw):
    low = raw.lower()
    for k, v in INSURERS:
        if k in low:
            return v
    return norm(raw)[:80]


def parse_date(block):
    m = DATE_RE.search(block[:900])
    if not m:  # a bare "Date: 05/06/2017" line in the award header
        m = re.search(r"^\s*Date\s*:?\s*(\d{1,2})[./-](\d{1,2})[./-](\d{2,4})", "\n".join(block.splitlines()[:7]), re.M | re.I)
    if not m:  # signature date at the end of the award ("Dated: 12.05.2017")
        ends = list(DATED_END.finditer(block[-500:]))
        m = ends[-1] if ends else None
    if not m:
        return ""
    d, mo, y = m.group(1), m.group(2), m.group(3)
    try:
        mo = int(mo) if mo.isdigit() else MONTHS.get(mo[:3].lower())
        d, y = int(d), int(y)
        y = y + 2000 if y < 100 else y
        if mo and 1 <= mo <= 12 and 1 <= d <= 31 and 1995 <= y <= 2030:
            return f"{y:04d}-{mo:02d}-{d:02d}"
    except (ValueError, TypeError):
        pass
    return ""


def to_num(s):
    try:
        v = float(s.replace(",", ""))
        return v if v >= 100 else None
    except ValueError:
        return None


def office_from_ref(ref):
    for code, office in REF_CODES.items():
        if re.search(rf"(?:^|[/\-]){code}(?:[/\-]|$)", ref, re.I):
            return office
    return ""


def fy_from_ref(ref):
    """Financial year encoded in the complaint ref: AHD-G-048-1617-1459 -> 2016, 11.02.1042/2006-2007 -> 2006."""
    for pat in (r"-(\d{2})(\d{2})-", r"(20\d{2})-(?:20)?(\d{2})\b", r"/(\d{2})-(\d{2})$"):
        m = re.search(pat, ref)
        if m:
            a, b = m.group(1), m.group(2)
            a = int(a) if len(a) == 4 else 2000 + int(a)
            if (a + 1) % 100 == int(b) % 100 and 1998 <= a <= 2030:
                return a
    return None


VERDICT = re.compile(r"directed\s+to\s+(?:pay|settle|process)|complaint\s+(?:is|was|stands)\s+(?:\w+\s+)?(?:allowed|dismissed|admitted)|fail(?:s|ed)?\s+to\s+succeed|award\s+is\s+passed|ex[\s-]?gratia|Decision\s*:|(?:repudiation|decision)\s+(?:was|is)\s+upheld", re.I)


def split_pre_post(block):
    pre, post, how = _split(block)
    m = VERDICT.search(pre)  # leakage guard: never leave a verdict phrase on the model-visible side
    if m:
        start = max(pre.rfind(". ", 0, m.start()) + 2, 0) if pre.rfind(". ", 0, m.start()) >= 0 else 0
        pre, post, how = pre[:start].strip(), (pre[start:] + " " + post).strip(), how + "+guard"
    return pre, post, how


def _split(block):
    """1) explicit section header (Decision/Held/...), else 2) walk back from the end over decision-cue sentences."""
    m = SECTION_CUT.search(block)
    if m and m.start() > 150:
        return norm(block[:m.start()]), norm(block[m.start():]), "header"
    sents = [s for s in SENT_SPLIT.split(norm(block)) if s]
    if len(sents) < 3:
        return norm(block), "", "none"
    cut = len(sents)
    for i in range(len(sents) - 1, 1, -1):
        if DECISION_CUE.search(sents[i]):
            cut = i
        elif cut < len(sents):
            break
    # v3.2: an ordinary sentence inside the decision used to stop the walk-back above, leaving the ruling in the facts.
    # Also cut at the first sentence (after the first two) that only the ombudsman's own reasoning would contain.
    strong = next((i for i in range(2, len(sents)) if STRONG_CUE.search(sents[i])), len(sents))
    cut = min(cut, strong)
    if cut == len(sents):
        return norm(block), "", "none"
    return " ".join(sents[:cut]), " ".join(sents[cut:]), "sentences"


def first_match(rules, text):
    for label, pat in rules:
        if re.search(pat, text, re.I):
            return label
    return "UNKNOWN"


def guess_outcome(post, block):
    text = post or norm(block)[-1200:]
    sents = [s for s in SENT_SPLIT.split(text) if s]
    for window in (3, 6, len(sents)):
        label = first_match(OUTCOME_RULES, " ".join(sents[-window:]))
        if label != "UNKNOWN":
            return label
    return "UNKNOWN"


def redact(text, complainant):
    names = re.sub(r"^(?:Mr|Mrs|Ms|Smt|Shri|Sri|Sh|Dr|Kum|Master)\.?\s+", "", complainant.strip(), flags=re.I)
    tokens = [t for t in re.split(r"[\s.]+", names) if len(t) >= 3 and t[0].isupper()]
    for t in sorted(set(tokens), key=len, reverse=True):
        text = re.sub(rf"\b{re.escape(t)}\b", "[NAME]", text)
    return text


# ----------------------------------------------------------------- blocks
def merged_lines(text):
    """Join 'Name' / 'Vs' / 'Insurer' and 'In the matter of Name' / 'Vs Insurer' into one line."""
    raw = [ln.strip() for ln in text.splitlines()]
    out, i = [], 0
    while i < len(raw):
        ln = raw[i]
        if VS_ONLY.match(ln) and out and i + 1 < len(raw):
            out[-1] = f"{out[-1]} Vs {raw[i + 1]}"
            i += 2
            continue
        if VS_LEAD.match(ln) and out and len(out[-1]) < 120 and not out[-1].endswith("."):
            out[-1] = f"{out[-1]} {ln}"
            i += 1
            continue
        out.append(ln)
        i += 1
    return out


def iter_blocks(text):
    lines = merged_lines(text)
    starts, office_at, office = [], {}, ""
    for i, ln in enumerate(lines):
        if len(ln) < 90 and OFFICE_HDR.search(ln) and re.search(r"ombudsman|centre|office", ln, re.I):
            office = CANON_OFFICE.get(OFFICE_HDR.search(ln).group(1).upper(), OFFICE_HDR.search(ln).group(1).upper())
        if len(ln) < 220 and PARTY.match(ln):
            s = i
            for back in range(1, 8):  # pull back over the award's header lines (case no, date, policy no, office...)
                j = i - back
                if j < 0 or (starts and j <= starts[-1]) or not (HEADER_LIKE.search(lines[j]) or (lines[j].isupper() and len(lines[j]) < 60)) or len(lines[j]) > 90:
                    break
                s = j
            if starts and s <= starts[-1]:
                continue
            starts.append(s)
            office_at[s] = office
    for k, s in enumerate(starts):
        e = starts[k + 1] if k + 1 < len(starts) else len(lines)
        body = [ln for ln in lines[s:e] if not re.fullmatch(r"[$*_\-= ]{5,}", ln)]
        block = "\n".join(body).strip()
        if len(block) > 250:
            yield office_at[s], block


def parse_text(name, text):
    category = "group" if "group" in name.lower() else "overseas" if "overseas" in name.lower() else "individual"
    rows = []
    for office_hdr, block in iter_blocks(text):
        head = block.splitlines()[:6]
        party = next((PARTY.match(ln) for ln in head if PARTY.match(ln)), None)
        complainant = party.group("complainant") if party else ""
        head9 = "\n".join(block.splitlines()[:9])
        case = COMPLAINT_REF.search(head9) or CASE_LINE.search(head9)  # prefer the complaint/case no. over the award no.
        ref = case.group(1).rstrip(".") if case else ""
        award_no = AWARD_NO.search(head9)
        office = office_from_ref(ref) or office_hdr
        hdr_office = OFFICE_HDR.search("\n".join(head[:3]))
        if not office and hdr_office:
            office = CANON_OFFICE.get(hdr_office.group(1).upper(), hdr_office.group(1).upper())
        pre, post, how = split_pre_post(block)
        claimed = [to_num(a) for a in CLAIMED_RE.findall(pre)]
        awarded = [to_num(a) for a in AWARDED_RE.findall(post)]
        rows.append({
            "source_file": name,
            "policy_category": category,
            "case_ref": ref,
            "award_no": award_no.group(1).rstrip(".") if award_no else "",
            "office": office,
            "insurer": canon_insurer(party.group("insurer")) if party else "",
            "award_date": parse_date(block),
            "fy_start_from_ref": fy_from_ref(ref),
            "is_health": bool(HEALTH_RE.search(block)),
            "claimed_amount_guess": next((a for a in claimed if a), None),
            "awarded_amount_guess": next((a for a in reversed(awarded) if a), None),
            "reason_guess": first_match(REASON_RULES, pre),
            "outcome_guess": guess_outcome(post, block),
            "split_method": how,
            "pre_decision_text": redact(pre, complainant),
            "post_decision_text": redact(post, complainant),
            "text_sha1": hashlib.sha1(norm(block).lower().encode()).hexdigest(),
        })
    return rows


# ----------------------------------------------------------------- main
def main():
    rows = []
    sources = [(p.name, pdf_text(p)) for p in sorted(RAW.glob("*.pdf"))]
    if not sources:  # fall back to cached text only
        sources = [(p.name, p.read_text()) for p in sorted(CACHE.glob("*.txt"))]
    for name, text in sources:
        if len(text.strip()) < 200:
            continue
        r = parse_text(name, text)
        rows += r
        print(f"{name}: {len(r)} awards")

    df = pd.DataFrame(rows)
    before = len(df)
    df = df.drop_duplicates("text_sha1")
    has_ref = df["case_ref"].ne("")
    df = pd.concat([df[has_ref].drop_duplicates(["case_ref", "award_date", "insurer"]), df[~has_ref]])
    df = df.sort_values(["award_date", "case_ref"]).reset_index(drop=True)
    yr = pd.to_datetime(df["award_date"], errors="coerce").dt.year
    df["period_year"] = yr.fillna(df["fy_start_from_ref"] + 1)  # award year, else end of the complaint's FY
    df.insert(0, "award_id", [f"A{i:05d}" for i in range(len(df))])
    df.to_csv(OUT, index=False)

    h = df[df["is_health"]]
    print(f"\n{len(df)} awards ({before - len(df)} duplicates removed), {len(h)} health-related -> {OUT}")
    print("\nFill rates (health rows):")
    for c in ["case_ref", "office", "insurer", "award_date", "claimed_amount_guess", "awarded_amount_guess"]:
        filled = h[c].notna() & h[c].astype(str).ne("")
        print(f"  {c:22s} {filled.mean():6.1%}")
    print("\nSplit method:\n" + h["split_method"].value_counts().to_string())
    print("\nOffices:\n" + h["office"].replace("", "UNKNOWN").value_counts().to_string())
    print(f"\nRows with a usable year (award date or FY in ref): {h['period_year'].notna().mean():.1%}")
    print("Years:\n" + h["period_year"].value_counts().sort_index().to_string())
    print("\nOutcome guesses:\n" + h["outcome_guess"].value_counts().to_string())
    print("\nReason guesses:\n" + h["reason_guess"].value_counts().to_string())
    print("\nTop insurers:\n" + h["insurer"].replace("", "UNKNOWN").value_counts().head(12).to_string())
    if "--sample" in sys.argv:
        h.sample(min(100, len(h)), random_state=7).to_csv("data/audit_sample.csv", index=False)
        print("\n100-row audit sample (health rows) -> data/audit_sample.csv")


if __name__ == "__main__":
    main()
