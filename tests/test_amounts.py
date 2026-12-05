"""Tests for the finance amount extractor (appealgraph.finance.amounts).

Two kinds of test:
- Synthetic sentences below are invented for this file. They pin the money grammar, the clause rules and the
  leakage rule. They are agent-written and need a human review (see AI_USAGE.md).
- The six hand-investigated awards read the real local dataset by award_id. The expected values come from the
  project brief. They are skipped when data/awards_v4.csv is not present (CI has no data).
"""

import importlib.util
import json
from pathlib import Path

import pandas as pd
import pytest

from appealgraph.finance.amounts import extract_award, find_mentions, sentence_spans

ROOT = Path(__file__).resolve().parents[1]
AWARDS = ROOT / "data" / "awards_v4.csv"


def award(pre="", post="", outcome="ALLOWED", case_ref="", sha="t", award_id="T0"):
    return {"text_sha1": sha, "award_id": award_id, "case_ref": case_ref, "outcome_true": outcome,
            "pre_decision_text": pre, "post_decision_text": post}


# ----------------------------------------------------------------- money grammar
@pytest.mark.parametrize("text, value", [
    ("Rs. 50,000 was claimed", 50000.0),
    ("Rs 50000 was claimed", 50000.0),
    ("INR 50,000 was claimed", 50000.0),
    ("Rupees 50,000 was claimed", 50000.0),
    ("the sum of ₹50,000 was claimed", 50000.0),
    ("paid 50,000/- to him", 50000.0),
    ("₹1.5 lakh was claimed", 150000.0),
    ("Rs. 2 lakhs was claimed", 200000.0),
    ("1.25 lacs was claimed", 125000.0),
    ("₹1 crore was claimed", 10000000.0),
    ("Rs. 2.5 crores was claimed", 25000000.0),
    ("Rs. 12,000.50 was claimed", 12000.5),
    ("Rs. 1,25,000 was claimed", 125000.0),  # Indian grouping
    ("Rs. 125,000 was claimed", 125000.0),  # Western grouping
])
def test_money_formats_and_units(text, value):
    values = [m.value for m in find_mentions(text)]
    assert values == [value]


def test_typo_amounts_below_one_hundred_are_not_money():
    assert find_mentions("the form reads Rs. 13,- for the fee") == []


def test_abbreviation_full_stop_does_not_split_a_sentence():
    spans = sentence_spans("The insurer paid Rs. 8,000 in total. The complaint is partly allowed.")
    assert len(spans) == 2


# ----------------------------------------------------------------- classification and resolution
def test_directive_gives_awarded_amount():
    row = extract_award(award(post="The insurer is directed to pay the complainant Rs. 17,973."))
    assert row["awarded_inr"] == 17973.0
    assert row["awarded_source"] == "directive"


def test_claim_paid_and_stated_disallowance_are_read_from_facts():
    row = extract_award(award(
        pre="The complainant claimed Rs. 9,891. The insurer paid Rs. 8,055 and disallowed Rs. 1,836.",
        post="The complaint is dismissed.", outcome="DISMISSED"))
    assert (row["claimed_inr"], row["already_paid_inr"], row["disputed_inr"]) == (9891.0, 8055.0, 1836.0)
    assert row["disputed_method"] == "stated"


def test_disputed_falls_back_to_claim_minus_paid_when_not_stated():
    row = extract_award(award(pre="The complainant claimed Rs. 26,278. The insurer has paid Rs. 8,305."))
    assert row["disputed_inr"] == 17973.0
    assert row["disputed_method"] == "arithmetic"


def test_ex_gratia_is_not_a_contractual_award():
    row = extract_award(award(post="The insurer is directed to pay Rs. 4,000 as ex-gratia."))
    assert row["ex_gratia_inr"] == 4000.0
    assert row["awarded_inr"] is None or row["awarded_inr"] == ""


def test_offer_is_not_an_award():
    row = extract_award(award(pre="The insurer offered Rs. 600 towards the claim.", post="The complaint is dismissed.",
                              outcome="DISMISSED"))
    assert row["insurer_offered_inr"] == 600.0
    assert row["awarded_inr"] == 0.0


def test_two_different_claim_amounts_are_ambiguous_and_both_kept():
    row = extract_award(award(pre="The complainant claimed Rs. 40,000 for surgery and claimed Rs. 7,000 for medicines."))
    assert row["amount_status"] == "ambiguous"
    assert row["claimed_inr"] == ""
    assert row["review_required"] is True
    assert "claimed_ambiguous" in row["review_reasons"]


def test_missing_is_not_zero():
    row = extract_award(award(pre="The complainant describes a hospital stay.", post="The matter is remanded.",
                              outcome="REMANDED"))
    assert row["claimed_inr"] == "" and row["awarded_inr"] == ""
    assert row["amount_status"] == "missing"


def test_dismissed_with_no_directive_is_a_genuine_zero():
    row = extract_award(award(pre="The complainant claimed Rs. 5,000.", post="The complaint is dismissed.", outcome="DISMISSED"))
    assert row["awarded_inr"] == 0.0
    assert row["awarded_source"] == "dismissed_no_directive"


@pytest.mark.parametrize("ruling_amount", [5000, 2000])
def test_awarded_amount_above_disputed_is_flagged_not_clipped(ruling_amount):
    row = extract_award(award(pre="The complainant claimed Rs. 10,000. The insurer paid Rs. 9,000.",
                              post=f"The insurer is directed to pay Rs. {ruling_amount:,}."))
    assert row["disputed_inr"] == 1000.0
    assert row["awarded_inr"] == float(ruling_amount)  # not clipped to the disputed amount
    assert "awarded_exceeds_disputed" in row["review_reasons"]


def test_amount_in_a_sentence_citing_another_complaint_is_not_used():
    post = ("The insurer is directed to pay Rs. 1,00,000 in complaint GI-640/2011-12. "
            "The insurer is directed to settle and pay half of the admissible expenses.")
    row = extract_award(award(post=post, case_ref="GI-476/2011-2012"))
    assert row["awarded_inr"] == ""
    assert 100000.0 not in _candidate_values(row)
    assert "ruling_covers_other_complaints" in row["review_reasons"]


def test_percentage_award_is_flagged_without_an_amount():
    row = extract_award(award(post="The insurer is directed to pay 50 per cent of the admissible expenses.", case_ref=""))
    assert row["awarded_inr"] == ""
    assert row["awarded_percent"] == 50.0
    assert "percentage_award_only" in row["review_reasons"]


# ----------------------------------------------------------------- leakage rule
def test_claimed_and_paid_never_come_from_the_ruling():
    pre = "The complainant claimed Rs. 26,278."
    a = extract_award(award(pre=pre, post="The complaint is partly allowed."))
    b = extract_award(award(pre=pre, post="The complaint is partly allowed. The insurer paid Rs. 9,999 earlier."))
    assert a["claimed_inr"] == b["claimed_inr"] == 26278.0
    assert b["already_paid_inr"] == ""


def test_awarded_is_read_only_from_the_ruling():
    row = extract_award(award(pre="The insurer is directed to pay Rs. 3,000.", post="The complaint is allowed."))
    assert row["awarded_inr"] == ""


# ----------------------------------------------------------------- the six hand-investigated awards
def _candidate_values(row):
    return [c["value"] for c in json.loads(row["candidates"])]


def _load(award_id):
    if not AWARDS.exists():
        pytest.skip("data/awards_v4.csv not present (local data only)")
    df = pd.read_csv(AWARDS, dtype=str, keep_default_na=False, encoding="utf-8-sig")
    rec = df[df["award_id"] == award_id].iloc[0].to_dict()
    return extract_award(rec)


def test_A00039_directive_is_in_the_text_and_flagged():
    # The brief expected 34,590. That figure is not in the award text. The text reads "made payment of Rs. 34,950",
    # which is the parser's guess, so 34,950 is used and the case is flagged. Claimed is ambiguous: 65,384 and
    # 38,956 are both "claim of" amounts. See reports/finance/amount_audit.md.
    row = _load("A00039")
    assert row["awarded_inr"] == 34950.0
    assert row["review_required"] is True
    assert row["amount_status"] == "ambiguous"
    assert 65384.0 in _candidate_values(row)


def test_A00045_offered_600_is_not_an_award():
    row = _load("A00045")
    assert row["claimed_inr"] == 9891.0
    assert row["already_paid_inr"] == 8055.0
    assert row["disputed_inr"] == 1836.0
    assert row["insurer_offered_inr"] == 600.0
    assert row["awarded_inr"] == 0.0
    assert row["awarded_source"] == "dismissed_no_directive"


def test_A00065_positive_award_of_disputed_amount():
    row = _load("A00065")
    assert row["claimed_inr"] == 26278.0
    assert row["already_paid_inr"] == 8305.0
    assert row["disputed_inr"] == 17973.0
    assert row["awarded_inr"] == 17973.0
    assert row["amount_status"] == "complete"


def test_A00131_ex_gratia_is_not_a_contractual_award():
    row = _load("A00131")
    assert row["ex_gratia_inr"] == 4000.0
    assert row["awarded_inr"] == ""
    assert row["review_required"] is True


def test_A00151_other_complaints_amount_is_not_assigned():
    row = _load("A00151")
    assert row["awarded_inr"] == ""
    assert row["review_required"] is True
    assert 113262.0 not in _candidate_values(row)
    assert row["claimed_inr"] == 13984.0


def test_A00158_formal_direction_wins_and_discrepancy_is_flagged():
    row = _load("A00158")
    assert row["awarded_inr"] == 14119.0
    assert row["disputed_inr"] == 14419.0
    assert row["disputed_method"] == "arithmetic"
    assert "awarded_vs_claim_minus_paid" in row["review_reasons"]


# ----------------------------------------------------------------- no accidental overwrite
def test_script_refuses_to_overwrite_existing_output(tmp_path):
    spec = importlib.util.spec_from_file_location("extract_finance_amounts",
                                                  ROOT / "scripts" / "extract_finance_amounts.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    existing = tmp_path / "finance_amounts.csv"
    existing.write_text("keep me", encoding="utf-8")
    with pytest.raises(SystemExit):
        script.refuse_overwrite(existing)
    assert existing.read_text(encoding="utf-8") == "keep me"
