"""Independent human-written tests for splitting synthetic award narratives.

All complainants, insurers, dates, amounts, and case details below are invented.
The tests exercise the public split_pre_post() interface only.
"""
import importlib.util
from pathlib import Path

PARSER_PATH = Path(__file__).parents[1] / "scripts" / "parse_synopses.py"
spec = importlib.util.spec_from_file_location("parse_synopses", PARSER_PATH)
parser = importlib.util.module_from_spec(spec)
spec.loader.exec_module(parser)


# Synthetic award 1: the adjudicator's reasoning begins after the claim history.
AWARD_MEHTA = (
    "Rohan Mehta held a health policy issued by Cedar Shield Insurance. "
    "He was admitted to Lakeview Hospital for treatment of a fractured wrist. "
    "The hospital submitted bills totalling Rs. 42,600. "
    "Cedar Shield paid Rs. 18,000 and rejected the balance, citing an exclusion "
    "for certain implants. "
    "The Ombudsman has examined the discharge summary and the itemised bills. "
    "The records show that the implant was required for the covered surgery. "
    "The insurer is directed to reimburse the admissible balance."
)

# Synthetic award 2: transition words appear in the factual narrative.
AWARD_IYER = (
    "Nisha Iyer purchased a family floater policy from Northstar Health Assurance. "
    "Hence, she submitted a claim after her daughter received treatment for dengue. "
    "Therefore, the insurer requested the original laboratory reports. "
    "The reports were sent within the period stated in the policy. "
    "At the personal hearing, the Ombudsman considered the documents filed by both sides. "
    "The repudiation is not justified. The complaint is allowed."
)

# Synthetic award 3: a reference to the Ombudsman is part of the case history.
AWARD_KHAN = (
    "Sameer Khan approached the Insurance Ombudsman after Meridian General Insurance "
    "declined his motor add-on medical expense claim. "
    "He stated that the policy schedule included the relevant benefit. "
    "Meridian relied on a limitation printed in the policy wording. "
    "The Forum heard the parties and reviewed the schedule. "
    "The complaint is dismissed."
)

# Synthetic award 4: explicit section heading, with enough preceding text to be a header.
AWARD_DAS_HEADER = (
    "Ananya Das was insured under a hospital cash policy issued by Pinecrest Assurance. "
    "She was admitted for five days following an acute respiratory infection. "
    "She submitted the discharge card, prescriptions, and original hospital receipts. "
    "Pinecrest Assurance accepted the admission but disputed the number of payable days. "
    "The parties exchanged correspondence and attended a hearing before the office. "
    "The policy schedule and hospital records were placed before the adjudicating officer. "
    "The claim history and the insurer's response were considered in detail.\n"
    "Decision: The insurer shall release the balance hospital cash benefit."
)

# Synthetic award 5: no adjudication language; it should remain a single facts block.
AWARD_BOSE_NO_RULING = (
    "Arjun Bose held a travel medical policy issued by Summit General. "
    "He incurred expenses during a trip and sent the bills to the insurer. "
    "The insurer asked him to provide a translated copy of one receipt. "
    "He submitted the translation and requested an update on his claim."
)


def test_reasoning_and_order_are_separated_from_claim_history():
    facts, decision, method = parser.split_pre_post(AWARD_MEHTA)

    assert "Rohan Mehta" in facts
    assert "Rs. 42,600" in facts
    assert "Ombudsman has examined" not in facts
    assert decision.startswith("The Ombudsman has examined")
    assert "insurer is directed to reimburse" in decision
    assert method == "sentences"


def test_hence_and_therefore_in_claim_history_do_not_trigger_the_split():
    facts, decision, _ = parser.split_pre_post(AWARD_IYER)

    assert "Hence, she submitted a claim" in facts
    assert "Therefore, the insurer requested" in facts
    assert "At the personal hearing" not in facts
    assert decision.startswith("At the personal hearing")


def test_ombudsman_mentioned_as_a_party_contact_is_not_the_decision_start():
    facts, decision, _ = parser.split_pre_post(AWARD_KHAN)

    assert facts.startswith("Sameer Khan approached the Insurance Ombudsman")
    assert "Meridian relied on a limitation" in facts
    assert decision.startswith("The Forum heard the parties")
    assert "The complaint is dismissed" in decision


def test_explicit_decision_heading_is_preserved_in_the_decision_text():
    facts, decision, method = parser.split_pre_post(AWARD_DAS_HEADER)

    assert method == "header"
    assert "The policy schedule and hospital records" in facts
    assert "Decision:" not in facts
    assert decision.startswith("Decision:")
    assert "release the balance hospital cash benefit" in decision


def test_narrative_without_a_ruling_remains_unsplit():
    facts, decision, method = parser.split_pre_post(AWARD_BOSE_NO_RULING)

    assert facts == AWARD_BOSE_NO_RULING
    assert decision == ""
    assert method == "none"


def test_split_outputs_are_strings_and_never_both_empty():
    for award in (AWARD_MEHTA, AWARD_IYER, AWARD_KHAN, AWARD_DAS_HEADER,
                  AWARD_BOSE_NO_RULING):
        facts, decision, method = parser.split_pre_post(award)
        assert isinstance(facts, str)
        assert isinstance(decision, str)
        assert isinstance(method, str)
        assert facts or decision


def test_decision_text_is_not_accidentally_duplicated_in_facts():
    facts, decision, _ = parser.split_pre_post(AWARD_MEHTA)

    assert facts.strip() != decision.strip()
    assert "The insurer is directed" not in facts
    assert "The insurer is directed" in decision
