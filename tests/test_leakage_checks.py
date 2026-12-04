"""Tests for scripts/leakage_checks.py. The short texts are test fixtures, not data. Written by Claude, reviewed by a person."""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

spec = importlib.util.spec_from_file_location("leakage_checks", Path(__file__).parents[1] / "scripts" / "leakage_checks.py")
lc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lc)

LONG = " ".join(f"word{i}" for i in range(200))


def frame(rows):
    base = {"case_ref": "", "office": "X", "split_method": "sentences", "outcome_guess": "ALLOWED", "award_date": "", "fy_start_from_ref": "",
            "post_decision_text": "", "pre_decision_text": ""}
    out = pd.DataFrame([{**base, "award_id": f"A{i}", "text_sha1": f"h{i}", **r} for i, r in enumerate(rows)])
    out["group"] = out["period_year"].map(lc.group_of_year)
    return out


@pytest.mark.parametrize("year,group", [(2003, "none"), (2004, "train"), (2010, "train"), (2011, "val"), (2012, "val"), (2013, "test"),
                                        (2014, "test"), (2015, "none"), (2016, "shifted"), (2017, "shifted"), (2018, "none"), (None, "none"), ("", "none")])
def test_year_groups_match_the_rules(year, group):
    assert lc.group_of_year(year) == group


@pytest.mark.parametrize("text", ["The repudiation was set aside.", "The complaint is dismissed.", "Insurer directed to pay the claim.",
                                  "The Forum held that the claim was payable.", "The complaint was partly allowed.", "Award is passed."])
def test_ruling_words_are_found(text):
    assert lc.verdict_hits(text)


@pytest.mark.parametrize("text", ["The insurer repudiated the claim under clause 4.1.", "He was admitted to hospital for three days.", ""])
def test_ordinary_facts_are_not_flagged(text):
    assert not lc.verdict_hits(text)


def test_near_copies_across_groups_are_found():
    df = frame([{"period_year": 2005, "pre_decision_text": LONG}, {"period_year": 2013, "pre_decision_text": LONG + " extra"},
                {"period_year": 2011, "pre_decision_text": " ".join(f"other{i}" for i in range(200))}])
    pairs = lc.near_duplicate_pairs(df)
    assert [(a, b) for a, b, _ in pairs] == [(0, 1)]


def test_near_copies_in_the_same_group_or_outside_groups_are_ignored():
    df = frame([{"period_year": 2005, "pre_decision_text": LONG}, {"period_year": 2006, "pre_decision_text": LONG},
                {"period_year": 2015, "pre_decision_text": LONG}])
    assert lc.near_duplicate_pairs(df) == []


def test_case_numbers_shared_across_groups_ignore_spacing_and_case():
    df = frame([{"period_year": 2005, "case_ref": "GI/12 / 05"}, {"period_year": 2013, "case_ref": "gi/12/05"},
                {"period_year": 2005, "case_ref": "X1"}, {"period_year": 2006, "case_ref": "X1"},
                {"period_year": 2005, "case_ref": ""}, {"period_year": 2013, "case_ref": ""}])
    assert lc.shared_case_refs(df) == {"GI/12/05": ["test", "train"]}


def test_forbidden_columns_are_rejected():
    with pytest.raises(ValueError):
        lc.assert_no_forbidden(["insurer", "post_decision_text"])
    with pytest.raises(ValueError):
        lc.assert_no_forbidden(["outcome_guess"])
    with pytest.raises(ValueError):
        lc.assert_no_forbidden(["awarded_amount_guess"])
    lc.assert_no_forbidden(["insurer", "office", "period_year", "pre_decision_text"])


def test_date_counts():
    df = frame([{"period_year": 2006, "award_date": "2006-01-02", "fy_start_from_ref": "2005"},
                {"period_year": 2007, "award_date": "", "fy_start_from_ref": "2006"},
                {"period_year": 2004, "award_date": "2004-01-02", "fy_start_from_ref": "2008"},
                {"period_year": "", "award_date": ""}])
    assert lc.date_counts(df) == {"year_estimated": 1, "no_year": 1, "award_before_complaint_year": 1}


def test_length_probe_never_uses_test_rows_and_drops_unusable_rows():
    df = frame([{"period_year": 2005}, {"period_year": 2011}, {"period_year": 2013}, {"period_year": 2016},
                {"period_year": 2005, "split_method": "none"}, {"period_year": 2011, "outcome_guess": "UNKNOWN"},
                {"period_year": 2005, "outcome_guess": "REMANDED"}])
    train, val = lc.probe_rows(df)
    assert list(train["award_id"]) == ["A0"] and list(val["award_id"]) == ["A1"]


def probe_frame(leaky):
    rows = []
    for year in (2005, 2011):
        for i in range(300):
            win = i % 2 == 0
            n = (40 if win else 10) + i % 7 if leaky else 10 + (i * 37) % 41
            rows.append({"period_year": year, "outcome_guess": "ALLOWED" if win else "DISMISSED", "pre_decision_text": "word " * n + "."})
    return frame(rows)


def test_length_probe_catches_a_length_leak():
    pytest.importorskip("sklearn")
    r = lc.length_probe(probe_frame(leaky=True))
    assert r["gain"] > 0.3 and r["low"] > 0 and r["at_chance"] is False


def test_length_probe_passes_when_length_says_nothing():
    pytest.importorskip("sklearn")
    assert lc.length_probe(probe_frame(leaky=False))["at_chance"]
