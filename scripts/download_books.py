"""
Build a case-level dataset of Insurance Ombudsman HEALTH awards from cioins.co.in.

Run on your own laptop (the site must be reachable from your network).

Setup (once):
    pip install playwright requests pdfplumber pandas
    playwright install chromium

Steps (current workflow):
    python3 scripts/probe_books.py               # find surviving books -> data/pdf_urls.csv
    python3 scripts/download_books.py download   # download them into data/raw/
    python3 scripts/parse_synopses.py --sample   # parse -> data/awards_v3.csv (use this parser, not 'parse' below)

Legacy subcommands kept for reference:
    harvest  - walked the archive dropdowns; the archive page now redirects home, so it finds nothing
    parse    - v1 parser for the 2017+ award template; superseded by scripts/parse_synopses.py

Outputs:
    data/pdf_urls.csv   one row per PDF link found (with the dropdown path that produced it)
    data/raw/*.pdf      the original files (keep them; they are your provenance)
    data/awards.csv     one row per award, with raw text and best-effort extracted fields

Notes:
- 'outcome_guess' is a keyword heuristic. Treat it as a starting point and verify
  a sample by hand before using it as a label.
- 'pre_decision_text' cuts each award before the ombudsman's findings/decision.
  Audit this split (Phase 2 leakage check) before training anything on it.
- Complainant names are in the raw text. Redact before sharing or indexing.
"""

import csv
import hashlib
import re
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urljoin

ARCHIVE_URL = "https://cioins.co.in/AwardsHArchive"
DATA = Path("data")
RAW = DATA / "raw"
URLS_CSV = DATA / "pdf_urls.csv"
AWARDS_CSV = DATA / "awards.csv"

# Known public PDF locations, used as seeds in case the dropdown misses some.
SEED_URLS = [
    "https://www.cioins.co.in/AwardsMonthwise/Apr2021/Health_individual%20April%202021.pdf",
    "https://cioins.co.in/GIC/mediclaim/Mediclaim-Book17.pdf",
    "https://cioins.co.in/GIC/mediclaim/Individual%20Mediclaim%20-Gen27.pdf",
]

HEALTH_HINTS = ("health", "mediclaim", "medi claim", "hospital")


# ---------------------------------------------------------------- 1. harvest
def harvest():
    """Walk every combination of the archive page's dropdowns and record PDF links."""
    from playwright.sync_api import sync_playwright

    found = {}  # url -> dropdown path

    def record(url, path):
        if url and ".pdf" in url.lower():
            found.setdefault(urljoin(ARCHIVE_URL, url), " > ".join(path))

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        # Catch PDFs opened via network requests, not just <a href>.
        page.on("request", lambda req: record(req.url, ["network"]))
        page.goto(ARCHIVE_URL, wait_until="networkidle", timeout=90_000)

        def collect_links(path):
            for a in page.query_selector_all("a[href]"):
                record(a.get_attribute("href"), path)
            for fr in page.query_selector_all("iframe[src], embed[src], object[data]"):
                record(fr.get_attribute("src") or fr.get_attribute("data"), path)

        def walk(depth, path):
            selects = page.query_selector_all("select")
            if depth >= len(selects) or depth > 4:
                collect_links(path)
                return
            sel = selects[depth]
            options = [
                (o.get_attribute("value"), (o.inner_text() or "").strip())
                for o in sel.query_selector_all("option")
            ]
            options = [(v, t) for v, t in options if v not in (None, "", "0", "-1")]
            if not options:
                collect_links(path)
                return
            for value, text in options:
                try:
                    page.query_selector_all("select")[depth].select_option(value)
                    page.wait_for_load_state("networkidle", timeout=30_000)
                    time.sleep(0.8)  # be polite; the site is slow
                except Exception as e:
                    print(f"  skip {path + [text]}: {e}")
                    continue
                walk(depth + 1, path + [text])
                # Some pages expose a 'Submit'/'View' button after the last select.
                for btn in page.query_selector_all("button, input[type=submit]"):
                    label = (btn.inner_text() or btn.get_attribute("value") or "").lower()
                    if any(k in label for k in ("submit", "view", "search", "go")):
                        try:
                            btn.click()
                            page.wait_for_load_state("networkidle", timeout=30_000)
                            collect_links(path + [text, "after-submit"])
                        except Exception:
                            pass
                        break

        walk(0, [])
        browser.close()

    for u in SEED_URLS:
        found.setdefault(u, "seed")

    DATA.mkdir(exist_ok=True)
    with URLS_CSV.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["url", "dropdown_path", "looks_health"])
        for url, path in sorted(found.items()):
            looks = any(h in (url + path).lower() for h in HEALTH_HINTS)
            w.writerow([url, path, looks])
    n_health = sum(any(h in (u + p).lower() for h in HEALTH_HINTS) for u, p in found.items())
    print(f"Found {len(found)} PDF links ({n_health} look health-related) -> {URLS_CSV}")
    print("Open the CSV and check it against what you see in the browser dropdown.")


# --------------------------------------------------------------- 2. download
def download(health_only=True):
    import requests

    RAW.mkdir(parents=True, exist_ok=True)
    rows = list(csv.DictReader(URLS_CSV.open()))
    if health_only:
        rows = [r for r in rows if r["looks_health"] == "True"]
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (academic research; Plaksha University)"
    for i, r in enumerate(rows, 1):
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", unquote(r["url"].split("/", 3)[-1]))
        out = RAW / name
        if out.exists() and out.stat().st_size > 0:
            continue
        try:
            resp = s.get(r["url"], timeout=120)
            resp.raise_for_status()
            if not resp.content.startswith(b"%PDF"):
                print(f"[{i}/{len(rows)}] not a PDF, skipped: {r['url']}")
                continue
            out.write_bytes(resp.content)
            print(f"[{i}/{len(rows)}] {out.name} ({len(resp.content)//1024} KB)")
        except Exception as e:
            print(f"[{i}/{len(rows)}] FAILED {r['url']}: {e}")
        time.sleep(1.5)  # polite rate limit


# ------------------------------------------------------------------ 3. parse
# Award boundaries. Newer files (Rules 2017 template) carry "Award No"; older
# synopsis books start each case with "Case No." and "Award dated".
SPLIT_RE = re.compile(
    r"(?=(?:^|\n)\s*(?:AWARD\s*NO\s*[:.]|Case\s+of\s+M|Case\s*No\.?\s*[:.]?\s*[A-Z0-9]))",
    re.IGNORECASE,
)

FIELD_PATTERNS = {
    "award_no": r"Award\s*No\.?\s*[:.]?\s*([A-Z0-9/\-]+)",
    "complaint_ref": r"(?:REF(?:ERENCE)?\s*:?\s*NO|Complaint\s*Ref\.?\s*No|Case\s*No)\.?\s*[:.]?\s*([A-Z0-9/\-]+)",
    "insurer": r"Name\s+of\s+the\s+insurer\s*[:.]?\s*(.+)",
    "repudiation_date": r"Dates?\s+of\s+(?:repudiation|rejection|partial\s+settlement)[^\n:0-9]*[:.]?\s*([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{2,4}|NA)",
    "repudiation_reason": r"Reason\s+for\s+(?:repudiation|rejection|partial\s+settlement)\s*[:.]?\s*(.+)",
    "complaint_date": r"Date\s+of\s+(?:receipt|admission)\s+of\s+the\s+(?:Complaint|Annexure[^\n]*)\s*[:.]?\s*([0-9]{1,2}[./-][0-9]{1,2}[./-][0-9]{2,4})",
    "nature_of_complaint": r"Nature\s+of\s+(?:the\s+)?complaint\s*[:.]?\s*(.+)",
    "claim_amount": r"Amount\s+of\s+(?:the\s+)?claim\s*[:.]?\s*(?:Rs\.?|₹)?\s*([0-9,]+)",
    "relief_sought": r"Amount\s+of\s+relief\s+sought\s*[:.]?\s*(?:Rs\.?|₹)?\s*([0-9,]+)",
    "award_date": r"(?:Date\s+of\s+(?:Award|Order)|Award\s+dated|Date)\s*[:.]?\s*([0-9]{1,2}(?:st|nd|rd|th)?[\s./-]+[A-Za-z0-9]+[\s./-]+[0-9]{2,4})",
}

# Where the ombudsman's own reasoning starts. Everything before = pre-decision.
DECISION_MARKERS = re.compile(
    r"(?:Result\s+of\s+hearing|Observations?\s+and\s+conclusion|Observations?\s+of\s+the\s+(?:Forum|Ombudsman)"
    r"|Decision\s+and\s+reasons|I\s+have\s+(?:gone\s+through|perused|heard)|In\s+the\s+result|\bAWARD\b\s*\n)",
    re.IGNORECASE,
)

OUTCOME_RULES = [
    ("NON_ENTERTAINABLE", r"not\s+entertainable|non[\s-]entertainable|outside\s+the\s+(?:scope|jurisdiction)"),
    ("WITHDRAWN", r"withdrawn|settled\s+by\s+the\s+insurer\s+before|resolved\s+by\s+the\s+insurer"),
    ("PARTLY_ALLOWED", r"partly\s+allowed|partially\s+allowed|allowed\s+in\s+part|ex[\s-]?gratia"),
    ("ALLOWED", r"complaint\s+(?:is\s+)?allowed|directed\s+to\s+(?:pay|settle|admit)|is\s+hereby\s+directed|award(?:ed)?\s+(?:a\s+)?(?:sum|amount)\s+of"),
    ("DISMISSED", r"dismissed|fails\s+to\s+succeed|complaint\s+fails|no\s+(?:merit|relief)|not\s+sustainable|decision\s+of\s+the\s+insurer\s+is\s+(?:upheld|justified)"),
]


def guess_outcome(post_text):
    tail = post_text[-2500:]  # decisions sit at the end
    for label, pat in OUTCOME_RULES:
        if re.search(pat, tail, re.IGNORECASE):
            return label
    return "UNKNOWN"


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def parse():
    import pandas as pd
    import pdfplumber

    rows = []
    for pdf_path in sorted(RAW.glob("*.pdf")):
        try:
            with pdfplumber.open(pdf_path) as pdf:
                text = "\n".join((pg.extract_text() or "") for pg in pdf.pages)
        except Exception as e:
            print(f"cannot read {pdf_path.name}: {e}")
            continue
        if len(text.strip()) < 200:
            print(f"{pdf_path.name}: no text layer (scanned?) - needs OCR, skipped")
            continue
        chunks = [c for c in SPLIT_RE.split(text) if len(c.strip()) > 300]
        for idx, chunk in enumerate(chunks):
            row = {"source_file": pdf_path.name, "chunk_index": idx}
            for field, pat in FIELD_PATTERNS.items():
                m = re.search(pat, chunk, re.IGNORECASE)
                row[field] = clean(m.group(1))[:300] if m else ""
            m = DECISION_MARKERS.search(chunk)
            cut = m.start() if m else len(chunk)
            row["pre_decision_text"] = chunk[:cut].strip()
            row["post_decision_text"] = chunk[cut:].strip()
            row["split_found"] = bool(m)
            row["outcome_guess"] = guess_outcome(chunk[cut:]) if m else guess_outcome(chunk)
            row["full_text"] = chunk.strip()
            row["text_sha1"] = hashlib.sha1(clean(chunk).lower().encode()).hexdigest()
            rows.append(row)
        print(f"{pdf_path.name}: {len(chunks)} awards")

    df = pd.DataFrame(rows)
    if df.empty:
        print("No awards parsed. Check data/raw/ and send me one PDF.")
        return
    before = len(df)
    df = df.drop_duplicates("text_sha1")  # same award published twice
    df.to_csv(AWARDS_CSV, index=False)
    print(f"\n{len(df)} awards ({before - len(df)} exact duplicates removed) -> {AWARDS_CSV}")
    print("Field fill rates:")
    for col in FIELD_PATTERNS:
        print(f"  {col:22s} {(df[col] != '').mean():6.1%}")
    print(f"  {'split_found':22s} {df['split_found'].mean():6.1%}")
    print("Outcome guesses:\n" + df["outcome_guess"].value_counts().to_string())


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "harvest":
        harvest()
    elif cmd == "download":
        download(health_only="--all" not in sys.argv)
    elif cmd == "parse":
        parse()
    else:
        print(__doc__)
