"""Tests-first contract for scripts/audit_report.py."""
import importlib.util
from pathlib import Path

import pandas as pd

spec = importlib.util.spec_from_file_location("audit_report", Path(__file__).parents[1] / "scripts" / "audit_report.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def test_cohen_kappa_is_one_for_identical_labels():
    assert p.cohen_kappa(["Y", "N", "Y"], ["Y", "N", "Y"]) == 1.0


def test_cohen_kappa_is_negative_one_for_perfect_disagreement():
    assert p.cohen_kappa(["Y", "Y", "N", "N"], ["N", "N", "Y", "Y"]) == -1.0


def test_accuracy_counts_exact_matches():
    assert p.accuracy(["A", "B", "C", "D"], ["A", "X", "C", "X"]) == 0.5


def test_wilson_interval_is_bounded_for_edge_cases():
    low_zero, high_zero = p.wilson_interval(0, 10)
    low_all, high_all = p.wilson_interval(10, 10)
    assert 0 <= low_zero <= high_zero <= 1
    assert 0 <= low_all <= high_all <= 1
    assert low_zero == 0
    assert high_all == 1


def test_wilson_interval_contains_observed_proportion():
    low, high = p.wilson_interval(7, 10)
    assert low <= 0.7 <= high


def test_development_rows_excludes_2013_and_2014_test_years():
    table = pd.DataFrame({"period_year": [2010, 2011, 2012, 2013, 2014, 2016],
                          "case": ["a", "b", "c", "d", "e", "f"]})
    result = p.development_rows(table)
    assert result["case"].tolist() == ["a", "b", "c"]
    assert not result["period_year"].isin([2013, 2014]).any()
