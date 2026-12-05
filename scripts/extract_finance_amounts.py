"""

Finance amounts: one row per award in data/finance/finance_amounts_v1.1.csv (Finance Layer, Phase B).
Usage (from the repo root):
    python3 scripts/extract_finance_amounts.py

Reads data/awards_v4.csv (never modifies it) and writes:
- data/finance/finance_amounts_v1.1.csv: amounts per award, joined on text_sha1, with status, review flags and evidence.
- reports/finance/amount_audit_v1.1.md: counts only.
- data/finance/amount_review_sample_v1.1.csv: 100 random train and validation awards for manual review.

Refuses to overwrite any of these files. Prints counts only. The evidence and sample files contain short
award-text windows, so they stay local (data/ is git-ignored).
"""

import hashlib
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from appealgraph.finance.amounts import EXTRACTOR_VERSION, extract_award  # noqa: E402

AWARDS = Path("data/awards_v4.csv")
OUT = Path("data/finance/finance_amounts_v1.1.csv")
REPORT = Path("reports/finance/amount_audit_v1.1.md")
SAMPLE = Path("data/finance/amount_review_sample_v1.1.csv")
SAMPLE_N, SAMPLE_SEED = 100, 20261205
AMOUNT_COLS = ["claimed_inr", "already_paid_inr", "disputed_inr", "awarded_inr", "insurer_offered_inr", "ex_gratia_inr",
               "settlement_inr"]
OUT_COLS = ["text_sha1", "award_id", *AMOUNT_COLS, "disputed_method", "awarded_source", "awarded_percent", "amount_status",
            "amount_confidence", "review_required", "review_reasons", "field_status", "amount_source", "amount_evidence",
            "candidates", "unit_seen", "other_case_mentions", "parser_version", "source_dataset_md5"]


def refuse_overwrite(*paths):
    existing = [str(p) for p in paths if p.exists()]
    if existing:
        sys.exit(f"Stopped: already exists, not overwriting: {', '.join(existing)}")


def md5(path):
    return hashlib.md5(path.read_bytes()).hexdigest()


def read_awards():
    return pd.read_csv(AWARDS, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def build(awards, digest):
    rows = []
    for rec in awards.to_dict("records"):
        out = extract_award(rec)
        out["unit_seen"] = out.pop("units_seen")
        out["amount_source"] = out.pop("field_sources")
        out["source_dataset_md5"] = digest
        rows.append(out)
    return pd.DataFrame(rows, columns=OUT_COLS)


def audit_markdown(df, awards):
    group = awards["group"].values
    lines = ["# Amount extraction audit (counts only)", "",
             f"Extractor `{EXTRACTOR_VERSION}` on `data/awards_v4.csv` (md5 `{df['source_dataset_md5'].iloc[0]}`), {len(df)} awards.",
             "No award text is in this report. Evidence and candidate values live in the local CSV.", "",
             "## Amount status by group", "", "| group | awards | complete | partial | ambiguous | missing | review required |",
             "|---|---|---|---|---|---|---|"]
    for g in ["train", "val", "test", "shifted", "none"]:
        sub = df[group == g]
        if len(sub) == 0:
            continue
        c = sub["amount_status"].value_counts()
        lines.append(f"| {g} | {len(sub)} | {c.get('complete', 0)} | {c.get('partial', 0)} | {c.get('ambiguous', 0)} | "
                     f"{c.get('missing', 0)} | {int(sub['review_required'].sum())} |")
    lines += ["", "## Fields filled (any group)", "", "| field | filled | share |", "|---|---|---|"]
    for col in AMOUNT_COLS:
        filled = int((df[col] != "").sum())
        lines.append(f"| {col} | {filled} | {filled / len(df):.1%} |")
    lines += ["", "## Where awarded amounts come from", "", "| source | awards |", "|---|---|"]
    for src, n in df["awarded_source"].value_counts().items():
        lines.append(f"| {src or '(none)'} | {n} |")
    lines += ["", "## Review reasons (an award can have several)", "", "| reason | awards |", "|---|---|"]
    reasons = pd.Series([r for s in df["review_reasons"] for r in s.split(";") if r]).value_counts()
    for reason, n in reasons.items():
        lines.append(f"| {reason} | {n} |")
    lines += ["", "## Known limits", "",
              "- Awarded amounts are found for only part of the allowed or partly allowed awards. Most of the rest have no "
              "directive amount the rules can read (`allowed_without_amount`). They stay missing, never zero.",
              "- The rules pick out ruling wording such as 'directed to pay', 'payment of', 'made payment of'. Wording outside "
              "those phrases is not read.",
              "- A claimed or paid amount with two different values in the facts is left ambiguous, not chosen.",
              "- Recovery ratios above 1 and ruling amounts that exceed the disputed amount are flagged, not clipped.",
              "- Value-presence precision was assessed in a separate 100-record manual review; "
              "see `reports/finance/amount_audit_v1.2.md` for results and limitations.",
              "- Rule development involved six manually investigated awards and "
              "class-level counts across dataset groups. One manually "
              "investigated award came from the 2013 test period. This represents "
              "prior exposure to test-period information during development. "
              "The test period is therefore not claimed to have been "
              "completely untouched.",
              "- The 100-record manual review sample is drawn only from the "
              "training and validation groups. Test-group awards are not "
              "included in that sample."]

    return "\n".join(lines) + "\n"


def review_sample(df, awards):
    pool = df[awards["group"].isin(["train", "val"]).values]
    picked = pool.sample(n=min(SAMPLE_N, len(pool)), random_state=SAMPLE_SEED)
    sample = picked.merge(awards[["text_sha1", "group", "office", "pre_decision_text", "post_decision_text"]],
                          on="text_sha1", how="left")
    sample["check_claimed_ok"] = ""
    sample["check_awarded_ok"] = ""
    sample["check_disputed_ok"] = ""
    sample["check_notes"] = ""
    return sample


def main():
    refuse_overwrite(OUT, REPORT, SAMPLE)
    awards = read_awards()
    df = build(awards, md5(AWARDS))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)
    REPORT.write_text(audit_markdown(df, awards), encoding="utf-8")
    review_sample(df, awards).to_csv(SAMPLE, index=False)
    print(f"{OUT}: {len(df)} awards")
    print("amount status:", df["amount_status"].value_counts().to_dict())
    print("review required:", int(df["review_required"].sum()), "of", len(df))
    print(f"{REPORT} written; {SAMPLE} written ({min(SAMPLE_N, int(awards['group'].isin(['train', 'val']).sum()))} rows)")


if __name__ == "__main__":
    main()
