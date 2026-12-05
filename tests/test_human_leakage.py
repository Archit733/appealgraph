"""Human tests for year grouping and ruling-word leak detection."""
import importlib.util
from pathlib import Path

import pandas as pd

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

# ---------------------------------------------------------------------------
# Synthetic length-probe tests. These rows are fictional and contain no award
# text. Each office/group has at least 120 rows.


def _length_probe_table(*, within_office_leak=False, include_test_rows=False):
    rows = []
    for group in ("train", "val"):
        for office in ("X", "Y"):
            # Office X has more allowed outcomes and office Y more dismissed
            # outcomes. In the no-leak case, length is constant within office,
            # so it carries no additional outcome information once office is
            # accounted for.
            if office == "X":
                labels = ["ALLOWED"] * 90 + ["DISMISSED"] * 30
                office_length = 40
            else:
                labels = ["ALLOWED"] * 30 + ["DISMISSED"] * 90
                office_length = 10

            for i, outcome in enumerate(labels):
                if within_office_leak:
                    word_count = 40 if outcome == "ALLOWED" else 10
                else:
                    word_count = office_length
                rows.append({
                    "group": group,
                    "office": office,
                    "split_method": "sentences",
                    "outcome_guess": outcome,
                    "pre_decision_text": "word " * word_count,
                })

    if include_test_rows:
        for group, office, outcome, word_count in (
            ("test", "X", "ALLOWED", 200),
            ("test", "Y", "DISMISSED", 1),
            ("shifted", "X", "DISMISSED", 1),
            ("shifted", "Y", "ALLOWED", 200),
        ):
            for _ in range(120):
                rows.append({
                    "group": group,
                    "office": office,
                    "split_method": "sentences",
                    "outcome_guess": outcome,
                    "pre_decision_text": "word " * word_count,
                })

    return pd.DataFrame(rows)


def test_length_probe_office_explains_outcomes_but_length_does_not():
    table = _length_probe_table(within_office_leak=False)
    result = p.length_probe(table, n_boot=300)
    assert result["at_chance"] is True


def test_length_probe_detects_length_leak_within_each_office():
    table = _length_probe_table(within_office_leak=True)
    result = p.length_probe(table, n_boot=300)
    assert result["at_chance"] is False


def test_length_probe_is_invariant_to_test_year_rows():
    table = _length_probe_table(include_test_rows=True)
    before = p.length_probe(table, n_boot=300)

    changed = table.copy()
    test_mask = changed["group"].isin(["test", "shifted"])
    changed.loc[test_mask, "outcome_guess"] = changed.loc[test_mask, "outcome_guess"].map(
        {"ALLOWED": "DISMISSED", "DISMISSED": "ALLOWED"}
    )
    changed.loc[test_mask, "pre_decision_text"] = "word " * 500
    after = p.length_probe(changed, n_boot=300)

    assert after == before

