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

from appealgraph.finance.amounts import CASE_REF_RE, extract_award, find_mentions, sentence_spans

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
    assert row["awarded_inr"] == ""  # no monetary award, not a zero (see test_dismissed_with_no_directive...)
    assert row["awarded_source"] == "dismissed_no_directive"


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


def test_dismissed_with_no_directive_is_no_monetary_award_not_zero():
    row = extract_award(award(pre="The complainant claimed Rs. 5,000.", post="The complaint is dismissed.", outcome="DISMISSED"))
    assert row["awarded_inr"] == ""  # missing, not 0.0
    assert row["awarded_source"] == "dismissed_no_directive"
    assert row["field_status"] and '"awarded": "no_award"' in row["field_status"]
    assert row["amount_status"] == "partial"  # the claim is known, the disputed amount is not


def test_dismissed_with_disputed_amount_known_is_complete_with_no_award():
    row = extract_award(award(pre="The complainant claimed Rs. 9,891. The insurer paid Rs. 8,055 and disallowed Rs. 1,836.",
                              post="The complaint is dismissed.", outcome="DISMISSED"))
    assert row["awarded_inr"] == ""
    assert row["awarded_source"] == "dismissed_no_directive"
    assert row["amount_status"] == "complete"
    assert row["review_required"] is False


def test_allowed_without_directive_has_no_no_award_source():
    row = extract_award(award(pre="The complainant claimed Rs. 5,000.", post="The complaint is allowed.", outcome="ALLOWED"))
    assert row["awarded_inr"] == ""
    assert row["awarded_source"] == ""
    assert "allowed_without_amount" in row["review_reasons"]


def test_dismissal_of_one_complaint_does_not_imply_no_award_for_another():
    # Two complaint numbers in one record: the dismissal may belong to the other complaint. No inference.
    row = extract_award(award(
        pre="Case No. G 11.012.0145. The complainant claimed Rs. 9,238.",
        post="Case No. G 11.004.0163. The claim was for Rs. 12,750 and the complaint is dismissed.",
        outcome="DISMISSED", case_ref=""))
    assert row["awarded_inr"] == ""
    assert row["awarded_source"] == ""
    assert "multiple_complaint_refs" in row["review_reasons"]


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
    assert row["awarded_inr"] == ""  # no monetary award: missing, not zero
    assert row["awarded_source"] == "dismissed_no_directive"


def test_A00065_positive_award_of_disputed_amount():
    row = _load("A00065")
    assert row["claimed_inr"] == 26278.0
    assert row["already_paid_inr"] == 8305.0
    assert row["disputed_inr"] == 17973.0
    assert row["awarded_inr"] == 17973.0
    assert row["amount_status"] == "complete"


def test_A01807_directive_amount_is_distinct_from_disputed_amount():
    row = _load("A01807")

    assert row["disputed_inr"] == 4966.0
    assert row["awarded_inr"] == 4950.0
    assert row["awarded_source"] == "directive"
    assert row["ex_gratia_inr"] == ""
    assert row["review_required"] is False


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


def test_A02312_dismissed_with_no_directive_is_not_a_zero_award():
    # Outcome DISMISSED, no monetary award directed. The old extractor wrote awarded 0.0 here.
    row = _load("A02312")
    assert row["awarded_inr"] == ""
    assert row["awarded_source"] == "dismissed_no_directive"


def test_A01978_ex_gratia_is_classified_and_the_record_is_flagged():
    # First complaint G 11.012.0145 gets Rs 5,000 ex-gratia. The second complaint G 11.004.0163 (Rs 12,750 claim,
    # dismissed) is in the same text. The dismissal must not clear the first complaint, and 12,750 is not used.
    row = _load("A01978")
    assert row["ex_gratia_inr"] == 5000.0
    assert row["awarded_inr"] == ""
    assert row["awarded_source"] == ""  # not "dismissed_no_directive": the second complaint's dismissal is not inferred
    assert row["review_required"] is True
    assert "ex_gratia_unlinked_to_complaint" in row["review_reasons"]
    assert "multiple_complaint_refs" in row["review_reasons"]
    assert 12750.0 not in _candidate_values(row)


def test_A00391_principal_is_kept_and_interest_is_not_a_percentage_or_an_amount():
    # Directed to settle Rs 60,000 and to pay 8% interest from 13.5.2004 until payment. Principal only.
    row = _load("A00391")
    assert row["awarded_inr"] == 60000.0
    assert row["awarded_source"] == "directive"
    assert row["awarded_percent"] == ""  # the 8% is interest, not a share of the award
    assert "interest_directed_not_extracted" in row["review_reasons"]


# ----------------------------------------------------------------- ex-gratia wording (A01978 phrase and variants)
A01978_PHRASE = "In view of above an amount of Rs.5000/- is allowed as ex- gratia."


def test_A01978_exact_ex_gratia_phrase_is_classified_as_ex_gratia_not_award():
    post = A01978_PHRASE + " The complaint G 11.004.0163 is dismissed."
    row = extract_award(award(post=post, case_ref="G 11.012.0145"))
    assert row["ex_gratia_inr"] == 5000.0
    assert row["awarded_inr"] == ""


@pytest.mark.parametrize("phrase", [
    "ex-gratia", "ex gratia", "ex- gratia", "ex -gratia", "Ex-Gratia", "ex  gratia",
])
def test_ex_gratia_spacing_variants_are_ex_gratia(phrase):
    row = extract_award(award(post=f"The insurer is directed to pay Rs. 5,000 as {phrase}."))
    assert row["ex_gratia_inr"] == 5000.0
    assert row["awarded_inr"] == ""


# ----------------------------------------------------------------- complaint references
@pytest.mark.parametrize("text, ref", [
    ("Case No. G 11.012.0145 Sri X", "G 11.012.0145"),
    ("Hyderabad Case No. : G 11.004.0163 Smt K", "G 11.004.0163"),
    ("Complaint GI-476/2011-2012 is allowed", "GI-476/2011-2012"),  # existing format retained
    ("Complaint G-63/11/20/12-13 is partly allowed", "G-63/11/20/12-13"),
])
def test_complaint_reference_formats_are_detected(text, ref):
    assert [m.group() for m in CASE_REF_RE.finditer(text)] == [ref]


@pytest.mark.parametrize("text", [
    "The award is dated 28.09.2007 and the policy began 3.10.2001.",
    "The repudiation date was 13.5.2004 and the hearing on 20.07.2006.",
    "The form reads Rs 12.50 and 1.250.4500 per day.",
])
def test_dates_and_numbers_are_not_complaint_references(text):
    assert CASE_REF_RE.findall(text) == []


def test_two_complaint_numbers_in_one_record_are_flagged_for_review():
    row = extract_award(award(pre="Case No. G 11.012.0145. The complainant claimed Rs. 9,238.",
                              post="The complaint is allowed.", case_ref="G 11.012.0145"))
    assert "multiple_complaint_refs" not in row["review_reasons"]  # one distinct number only
    row = extract_award(award(pre="Case No. G 11.012.0145. The complainant claimed Rs. 9,238.",
                              post="Case No. G 11.004.0163. The complaint is allowed.", case_ref="G 11.012.0145"))
    assert "multiple_complaint_refs" in row["review_reasons"]


def test_same_complaint_written_two_ways_is_one_reference():
    row = extract_award(award(pre="Case No. GI-476/2011-12. The complainant claimed Rs. 9,891.",
                              post="Complaint GI-476/2011-2012 is allowed.", case_ref="GI-476/2011-2012"))
    assert "multiple_complaint_refs" not in row["review_reasons"]


def test_multi_complaint_record_without_own_number_gives_no_directive_amount():
    # No own complaint number and two numbers in the ruling: no reliable boundary, so the directive is not assigned.
    post = ("The insurer is directed to pay Rs. 25,000 in complaint GI-640/2011-12. "
            "The insurer is directed to pay Rs. 9,000 in complaint GI-476/2011-2012.")
    row = extract_award(award(post=post, case_ref=""))
    assert row["awarded_inr"] == ""
    assert "ruling_covers_other_complaints" in row["review_reasons"]


# ----------------------------------------------------------------- interest
def test_interest_is_flagged_and_never_added_to_principal():
    row = extract_award(award(post=("The insurer is directed to pay Rs. 60,000 with 8% interest from 13.5.2004 "
                                    "till the date of payment.")))
    assert row["awarded_inr"] == 60000.0
    assert row["awarded_percent"] == ""
    assert "interest_directed_not_extracted" in row["review_reasons"]


def test_percentage_share_of_expenses_is_still_a_percentage_award():
    row = extract_award(award(post="The insurer is directed to pay 50 per cent of the admissible expenses."))
    assert row["awarded_percent"] == 50.0
    assert "interest_directed_not_extracted" not in row["review_reasons"]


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
