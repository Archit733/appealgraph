"""Human tests for year grouping and ruling-word leak detection."""
import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("leakage_checks", Path(__file__).parents[1] / "scripts" / "leakage_checks.py")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def test_group_of_year_known_boundaries():
    assert p.group_of_year(2004) == "train"
    assert p.group_of_year(2010) == "train"
    assert p.group_of_year(2011) == "val"
    assert p.group_of_year(2012) == "val"
    assert p.group_of_year(2013) == "test"
    assert p.group_of_year(2014) == "test"
    assert p.group_of_year(2016) == "shifted"
    assert p.group_of_year(2017) == "shifted"


def test_group_of_year_outside_ranges_and_missing_values():
    assert p.group_of_year(2015) == "none"
    assert p.group_of_year(2018) == "none"
    assert p.group_of_year(None) == "none"
    assert p.group_of_year("not a year") == "none"


def test_verdict_hits_finds_ruling_language():
    hits = p.verdict_hits("The Ombudsman held that the insurer's rejection was not justified.")
    assert hits
    assert any(name == "held_that" for name, _, _ in hits)


def test_verdict_hits_returns_empty_when_no_ruling_language():
    assert p.verdict_hits("The complainant submitted hospital bills and the insurer requested more documents.") == []
