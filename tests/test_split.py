"""Tests for how the parser separates facts from the decision. Short made-up texts, not data. Written by Claude, reviewed by a person."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("parse_synopses", Path(__file__).parents[1] / "scripts" / "parse_synopses.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)

FACTS = ("The complainant was covered under a mediclaim policy with the insurer. "
         "He was admitted to hospital for chest pain and claimed Rs. 50,000. "
         "The insurer repudiated the claim under clause 4.1 as a pre-existing disease. ")

# The bug: an ordinary sentence inside the decision part stopped the old walk-back, leaving the ruling in the facts.
GAP = FACTS + ("The Forum heard both parties on 12.05.2010. "
               "The complainant produced the discharge summary. "
               "The Forum observed that the ailment was not pre-existing. "
               "Hence the complaint is allowed.")


def test_ordinary_sentence_inside_the_decision_does_not_leave_the_ruling_in_the_facts():
    pre, post, how = p.split_pre_post(GAP)
    assert "Forum" not in pre
    assert pre.endswith("as a pre-existing disease.")
    assert post.startswith("The Forum heard both parties")
    assert how.startswith("sentences")


def test_weak_words_in_the_facts_do_not_start_the_decision():
    block = ("The complainant was covered under a mediclaim policy. "
             "Hence he lodged a claim with the insurer for his surgery. "
             "Therefore the insurer asked for the first consultation papers. "
             "The insurer then repudiated the claim as a pre-existing disease. "
             "The Forum observed that the papers showed a recent diagnosis. "
             "The complaint is allowed.")
    pre, post, _ = p.split_pre_post(block)
    assert "Hence he lodged a claim" in pre and "Therefore the insurer asked" in pre
    assert post.startswith("The Forum observed")


def test_mentioning_the_ombudsman_in_the_facts_does_not_start_the_decision():
    block = ("The complainant approached the Ombudsman on 01.06.2010 after his claim was rejected. "
             "He was covered under a group mediclaim policy. "
             "He was admitted for knee surgery and claimed Rs. 80,000. "
             "The insurer repudiated the claim under the two-year waiting period. "
             "The Forum held that the waiting period had not ended. "
             "The complaint is dismissed.")
    pre, post, _ = p.split_pre_post(block)
    assert pre.startswith("The complainant approached the Ombudsman")
    assert "waiting period." in pre
    assert post.startswith("The Forum held")


def test_facts_are_never_empty():
    block = ("The Forum observed the papers. The Forum heard the insurer. The Forum held that the claim is payable. "
             "The complaint is allowed.")
    pre, _, _ = p.split_pre_post(block)
    assert pre


def test_a_decision_heading_still_splits_at_the_heading():
    block = FACTS + "\nDecision: The Forum observed that the ailment was not pre-existing. The insurer is directed to pay."
    pre, post, how = p.split_pre_post(block)
    assert how == "header"
    assert "Forum" not in pre and post.startswith("Decision")


def test_awards_without_any_decision_sentence_stay_unsplit():
    _, post, how = p.split_pre_post(FACTS + "The complainant then wrote to the insurer again.")
    assert how == "none" and post == ""
