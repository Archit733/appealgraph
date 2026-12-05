"""Human-written tests for clause extraction and leakage safety."""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).parents[1] / "src" / "appealgraph"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SRC / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


c = load("clauses")
f = load("features")


# A. Clause extraction


def test_find_clauses_basic_case():
    assert c.find_clauses("rejected under clause 4.1 of the policy") == ["4.1"]


def test_find_clauses_accepts_exclusion_condition_and_no():
    assert c.find_clauses("Exclusion Clause No. 4.3 and Condition 5.3") == ["4.3", "5.3"]


def test_find_clauses_lists_each_clause_once():
    assert c.find_clauses("clause 4.1 applies; clause 4.1 was cited") == ["4.1"]


def test_find_clauses_does_not_truncate_multi_digit_clause():
    assert c.find_clauses("as per clause 4.10") == ["4.10"]


def test_find_clauses_sorts_numerically():
    assert c.find_clauses("clause 4.10, clause 4.3 and clause 4.1") == ["4.1", "4.3", "4.10"]


def test_find_clauses_ignores_numbers_without_clause_word():
    assert c.find_clauses("he stayed 4.1 days and paid Rs. 4,100") == []


def test_find_clauses_does_not_treat_legal_section_as_policy_clause():
    assert c.find_clauses("section 64VB of the Insurance Act") == []


# B. Separate facts and decision clause columns


def test_add_clause_columns_keeps_decision_clause_out_of_facts():
    awards = pd.DataFrame(
        [
            {
                "pre_decision_text": "rejected under clause 4.1",
                "post_decision_text": "clause 4.3 does not apply",
            }
        ]
    )

    result = c.add_clause_columns(awards)

    assert result.loc[0, "clauses_in_facts"] == "4.1"
    assert result.loc[0, "clauses_in_decision"] == "4.3"


def test_add_clause_columns_joins_multiple_fact_clauses_and_handles_empty_decision():
    awards = pd.DataFrame(
        [
            {
                "pre_decision_text": "clause 4.1 and clause 4.3",
                "post_decision_text": "",
            }
        ]
    )

    result = c.add_clause_columns(awards)

    assert result.loc[0, "clauses_in_facts"] == "4.1;4.3"
    assert result.loc[0, "clauses_in_decision"] == ""


# C. Safety: the decision-side clause must not be a model input


def test_clauses_in_decision_is_not_an_allowed_feature():
    with pytest.raises(ValueError, match="Ombudsman"):
        f.check_allowed(["clauses_in_decision"])

# D. Quote verification: reject invented and overly short quotations


def test_quote_in_text_accepts_case_and_whitespace_variations():
    quote = "any pre-existing condition is excluded"
    text = "Clause 4.1 reads: Any pre-existing   condition is excluded."
    assert c.quote_in_text(quote, text) is True


def test_quote_in_text_rejects_quote_not_present_in_text():
    quote = "illness in the first 30 days"
    text = "Clause 4.1 reads: Any pre-existing condition is excluded."
    assert c.quote_in_text(quote, text) is False


def test_quote_in_text_rejects_quotes_shorter_than_five_words():
    quote = "is excluded"
    text = "Clause 4.1 reads: Any pre-existing condition is excluded."
    assert c.quote_in_text(quote, text) is False

