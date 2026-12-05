"""Human-written contract tests for the dataset-v2 label resolver.

All fixtures are tiny, hand-built tables with fake award IDs and no award text.

Expected implementation:
    scripts/build_dataset_v2.py
    function: build_dataset_v2(awards, hand_labels, ai_labels, final_labels=None)

Input schemas:
- awards: award_id, text_sha1, period_year, split_method,
          outcome_guess, reason_guess
- hand_labels: text_sha1, annotator, outcome_true, reason_true, split_ok
  (one row per human annotator per award)
- ai_labels: text_sha1, outcome_ai, reason_ai
- final_labels: text_sha1, outcome_true, reason_true, split_ok

Expected output adds:
- outcome_true, outcome_source
- reason_true, reason_source
- target, group, text_ok

The builder is not present in the supplied repository snapshot yet. These are
tests-first specifications for that implementation.
"""

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

BUILDER_PATH = Path(__file__).parents[1] / "scripts" / "build_dataset_v2.py"
spec = importlib.util.spec_from_file_location("build_dataset_v2", BUILDER_PATH)
if spec is None or spec.loader is None:
    raise ImportError(f"Cannot load dataset-v2 builder at {BUILDER_PATH}")
p = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p)


def _awards(*rows):
    """Rows are (award_id, year, split_method, parser_outcome, parser_reason[, award_date])."""
    records = []
    for row in rows:
        if len(row) == 5:
            award_id, year, split_method, parser_outcome, parser_reason = row
            award_date = ""
        elif len(row) == 6:
            award_id, year, split_method, parser_outcome, parser_reason, award_date = row
        else:
            raise ValueError("Each award fixture needs five or six fields")
        records.append({
            "award_id": award_id,
            "text_sha1": f"hash-{award_id}",
            "period_year": "" if year is None else str(year),
            "award_date": award_date,
            "split_method": split_method,
            "outcome_guess": parser_outcome,
            "reason_guess": parser_reason,
        })
    return pd.DataFrame(records)


def _hand(*rows):
    """Rows are (award_id, annotator, outcome, reason, split_ok)."""
    return pd.DataFrame(
        [
            {
                "text_sha1": f"hash-{award_id}",
                "annotator": annotator,
                "outcome_true": outcome,
                "reason_true": reason,
                "split_ok": split_ok,
            }
            for award_id, annotator, outcome, reason, split_ok in rows
        ],
        columns=["text_sha1", "annotator", "outcome_true", "reason_true", "split_ok"],
    )


def _ai(*rows):
    """Rows are (award_id, outcome_ai, reason_ai)."""
    return pd.DataFrame(
        [
            {
                "text_sha1": f"hash-{award_id}",
                "outcome_ai": outcome,
                "reason_ai": reason,
            }
            for award_id, outcome, reason in rows
        ],
        columns=["text_sha1", "outcome_ai", "reason_ai"],
    )


def _final(*rows):
    """Rows are (award_id, final outcome, final reason, final split_ok)."""
    return pd.DataFrame(
        [
            {
                "text_sha1": f"hash-{award_id}",
                "outcome_true": outcome,
                "reason_true": reason,
                "split_ok": split_ok,
            }
            for award_id, outcome, reason, split_ok in rows
        ],
        columns=["text_sha1", "outcome_true", "reason_true", "split_ok"],
    )


def build(awards, hand=None, ai=None, final=None):
    return p.build_dataset_v2(
        awards,
        hand if hand is not None else _hand(),
        ai if ai is not None else _ai(),
        final_labels=final if final is not None else _final(),
    )


def test_hand_label_beats_conflicting_ai_label():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(("A", "Archit", "DISMISSED", "PED", "Y"))
    ai = _ai(("A", "ALLOWED", "WAIT"))

    result = build(awards, hand, ai).iloc[0]

    assert result["outcome_true"] == "DISMISSED"
    assert result["outcome_source"] == "hand"


def test_ai_label_beats_conflicting_parser_guess():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    ai = _ai(("A", "ALLOWED", "WAIT"))

    result = build(awards, ai=ai).iloc[0]

    assert result["outcome_true"] == "ALLOWED"
    assert result["outcome_source"] == "ai"


def test_parser_is_used_as_last_choice():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))

    result = build(awards).iloc[0]

    assert result["outcome_true"] == "DISMISSED"
    assert result["outcome_source"] == "parser"


def test_ai_unclear_is_skipped_in_favour_of_parser():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    ai = _ai(("A", "UNCLEAR", "UNCLEAR"))

    result = build(awards, ai=ai).iloc[0]

    assert result["outcome_true"] == "DISMISSED"
    assert result["outcome_source"] == "parser"


def test_parser_unknown_is_skipped_in_favour_of_ai():
    awards = _awards(("A", 2008, "header", "UNKNOWN", "UNKNOWN"))
    ai = _ai(("A", "ALLOWED", "WAIT"))

    result = build(awards, ai=ai).iloc[0]

    assert result["outcome_true"] == "ALLOWED"
    assert result["outcome_source"] == "ai"


def test_no_available_label_produces_blank_with_source_none():
    awards = _awards(("A", 2008, "header", "UNKNOWN", "UNKNOWN"))
    ai = _ai(("A", "UNCLEAR", "UNCLEAR"))

    result = build(awards, ai=ai).iloc[0]

    assert result["outcome_true"] == ""
    assert result["outcome_source"] == "none"


def test_outcome_and_reason_sources_are_resolved_independently():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(("A", "Archit", "ALLOWED", "", "Y"))
    ai = _ai(("A", "DISMISSED", "WAIT"))

    result = build(awards, hand, ai).iloc[0]

    assert result["outcome_true"] == "ALLOWED"
    assert result["outcome_source"] == "hand"
    assert result["reason_true"] == "WAIT"
    assert result["reason_source"] == "ai"


def test_conflicting_hand_labels_without_final_answer_raise_error():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(
        ("A", "Archit", "ALLOWED", "PED", "Y"),
        ("A", "Harsha", "DISMISSED", "PED", "Y"),
    )

    with pytest.raises(ValueError, match="conflict|clash|disagree"):
        build(awards, hand=hand)


def test_shared_final_answer_resolves_conflicting_hand_labels():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(
        ("A", "Archit", "ALLOWED", "PED", "Y"),
        ("A", "Harsha", "DISMISSED", "PED", "Y"),
    )
    final = _final(("A", "PARTLY_ALLOWED", "WAIT", "Y"))

    result = build(awards, hand=hand, final=final).iloc[0]

    assert result["outcome_true"] == "PARTLY_ALLOWED"
    assert result["outcome_source"] == "final"


def test_output_has_one_row_per_input_award_without_duplicates():
    awards = _awards(
        ("A", 2008, "header", "DISMISSED", "PED"),
        ("B", 2011, "sentences", "ALLOWED", "WAIT"),
        ("C", 2016, "header", "REMANDED", "DOCS"),
    )
    hand = _hand(
        ("A", "Archit", "DISMISSED", "PED", "Y"),
        ("A", "Harsha", "DISMISSED", "PED", "Y"),
        ("B", "Archit", "ALLOWED", "WAIT", "Y"),
    )

    result = build(awards, hand=hand)

    assert len(result) == len(awards)
    assert result["award_id"].is_unique
    assert set(result["award_id"]) == set(awards["award_id"])


@pytest.mark.parametrize(
    "bad_hand,bad_ai,bad_final",
    [
        (_hand(("A", "Archit", "PARTIALLY ALLOWED", "PED", "Y")), _ai(), _final()),
        (_hand(), _ai(("A", "ALLOWED", "HDSP")), _final()),
        (_hand(), _ai(), _final(("A", "ALLOWED", "HDSP", "Y"))),
    ],
)
def test_unknown_codes_in_any_label_file_raise_error(bad_hand, bad_ai, bad_final):
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))

    with pytest.raises(ValueError, match="unknown|invalid|unsupported|label"):
        build(awards, hand=bad_hand, ai=bad_ai, final=bad_final)


def test_target_mapping_and_nonbinary_outcomes():
    awards = _awards(
        ("A", 2008, "header", "ALLOWED", "PED"),
        ("B", 2008, "header", "PARTLY_ALLOWED", "WAIT"),
        ("C", 2008, "header", "DISMISSED", "HOSP"),
        ("D", 2008, "header", "REMANDED", "DOCS"),
        ("E", 2008, "header", "CLOSED_NO_AWARD", "OTHER"),
        ("F", 2008, "header", "NON_ENTERTAINABLE", "OTHER"),
        ("G", 2008, "header", "UNKNOWN", "UNKNOWN"),
    )

    result = build(awards).set_index("award_id")

    assert result.loc["A", "target"] == 1
    assert result.loc["B", "target"] == 1
    assert result.loc["C", "target"] == 0
    for award_id in ("D", "E", "F", "G"):
        assert result.loc[award_id, "target"] == ""


def test_year_group_column_is_present_and_uses_expected_boundaries():
    awards = _awards(
        ("A", 2004, "header", "ALLOWED", "PED"),
        ("B", 2010, "header", "ALLOWED", "PED"),
        ("C", 2011, "header", "ALLOWED", "PED"),
        ("D", 2012, "header", "ALLOWED", "PED"),
        ("E", 2013, "header", "ALLOWED", "PED"),
        ("F", 2014, "header", "ALLOWED", "PED"),
        ("G", 2016, "header", "ALLOWED", "PED"),
        ("H", 2017, "header", "ALLOWED", "PED"),
        ("I", 2015, "header", "ALLOWED", "PED"),
        ("J", 2018, "header", "ALLOWED", "PED"),
    )

    result = build(awards).set_index("award_id")

    assert "group" in result.columns
    expected = {
        "A": "train", "B": "train", "C": "val", "D": "val",
        "E": "test", "F": "test", "G": "shifted", "H": "shifted",
        "I": "none", "J": "none",
    }
    assert result["group"].to_dict() == expected


def test_text_ok_is_false_when_split_is_not_from_a_heading():
    awards = _awards(("A", 2008, "sentences", "DISMISSED", "PED"))
    hand = _hand(("A", "Archit", "DISMISSED", "PED", "Y"))

    result = build(awards, hand=hand).iloc[0]

    assert bool(result["text_ok"]) is False


def test_text_ok_is_false_when_outcome_source_is_ai():
    awards = _awards(("A", 2008, "header", "UNKNOWN", "PED"))
    ai = _ai(("A", "ALLOWED", "WAIT"))

    result = build(awards, ai=ai).iloc[0]

    assert result["outcome_source"] == "ai"
    assert bool(result["text_ok"]) is False


def test_text_ok_is_false_when_any_human_marked_split_not_ok():
    awards = _awards(("A", 2008, "header_v2", "DISMISSED", "PED"))
    hand = _hand(
        ("A", "Archit", "DISMISSED", "PED", "Y"),
        ("A", "Harsha", "DISMISSED", "PED", "N"),
    )

    result = build(awards, hand=hand).iloc[0]

    assert bool(result["text_ok"]) is False


def test_text_ok_is_true_for_heading_split_without_ai_outcome_or_human_n():
    awards = _awards(("A", 2008, "header_v2", "DISMISSED", "PED"))
    hand = _hand(
        ("A", "Archit", "DISMISSED", "PED", "Y"),
        ("A", "Harsha", "DISMISSED", "PED", "Y"),
    )

    result = build(awards, hand=hand).iloc[0]

    assert result["outcome_source"] == "hand"
    assert bool(result["text_ok"]) is True

# Additional dataset-v2 checks requested for the next implementation pass.

def test_text_ok_is_false_when_hand_split_check_is_blank():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(("A", "Archit", "DISMISSED", "PED", ""))
    result = build(awards, hand=hand).iloc[0]
    assert bool(result["text_ok"]) is False


def test_unmatched_hand_label_raises_error():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(("ORPHAN", "Archit", "DISMISSED", "PED", "Y"))
    with pytest.raises(ValueError, match="no award|unmatched|orphan"):
        build(awards, hand=hand)


def test_unmatched_ai_label_raises_error():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    ai = _ai(("ORPHAN", "ALLOWED", "WAIT"))
    with pytest.raises(ValueError, match="no award|unmatched|orphan"):
        build(awards, ai=ai)


def test_unmatched_final_label_raises_error():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    final = _final(("ORPHAN", "ALLOWED", "WAIT", "Y"))
    with pytest.raises(ValueError, match="no award|unmatched|orphan"):
        build(awards, final=final)


def test_final_outcome_source_and_hand_reason_source_are_independent():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(("A", "Archit", "DISMISSED", "PED", "Y"))
    final = _final(("A", "ALLOWED", "", "Y"))
    result = build(awards, hand=hand, final=final).iloc[0]
    assert result["outcome_true"] == "ALLOWED"
    assert result["outcome_source"] == "final"
    assert result["reason_true"] == "PED"
    assert result["reason_source"] == "hand"


def test_duplicate_identical_ai_outcomes_are_accepted():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    ai = _ai(("A", "ALLOWED", "WAIT"), ("A", "ALLOWED", "WAIT"))
    result = build(awards, ai=ai).iloc[0]
    assert result["outcome_true"] == "ALLOWED"
    assert result["outcome_source"] == "ai"


def test_conflicting_ai_outcomes_are_resolved_by_hand_label():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(("A", "Archit", "PARTLY_ALLOWED", "PED", "Y"))
    ai = _ai(("A", "ALLOWED", "WAIT"), ("A", "DISMISSED", "WAIT"))
    result = build(awards, hand=hand, ai=ai).iloc[0]
    assert result["outcome_true"] == "PARTLY_ALLOWED"
    assert result["outcome_source"] == "hand"


def test_conflicting_ai_outcomes_without_hand_resolution_raise_error():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    ai = _ai(("A", "ALLOWED", "WAIT"), ("A", "DISMISSED", "WAIT"))
    with pytest.raises(ValueError, match="AI labels conflict|ai.*conflict"):
        build(awards, ai=ai)


def test_year_estimated_is_false_when_award_date_is_present():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED", "2008-05-01"))
    result = build(awards).iloc[0]
    assert bool(result["year_estimated"]) is False


def test_year_estimated_is_true_when_year_exists_but_award_date_is_blank():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED", ""))
    result = build(awards).iloc[0]
    assert bool(result["year_estimated"]) is True


def test_year_estimated_is_false_when_year_and_award_date_are_blank():
    awards = _awards(("A", None, "header", "DISMISSED", "PED", ""))
    result = build(awards).iloc[0]
    assert bool(result["year_estimated"]) is False


def test_conflicting_hand_reasons_without_final_answer_raise_error():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    hand = _hand(
        ("A", "Archit", "DISMISSED", "PED", "Y"),
        ("A", "Harsha", "DISMISSED", "WAIT", "Y"),
    )
    with pytest.raises(ValueError, match="conflict|clash|disagree"):
        build(awards, hand=hand)


def test_duplicate_award_text_sha1_raises_error():
    awards = _awards(
        ("A", 2008, "header", "DISMISSED", "PED"),
        ("B", 2009, "header", "ALLOWED", "WAIT"),
    )
    awards.loc[1, "text_sha1"] = awards.loc[0, "text_sha1"]
    with pytest.raises(ValueError):
        build(awards)



# Pull request #1 follow-up: label schema and facts-text ruling-word checks.

def test_label_columns_accept_complete_required_schema():
    table = pd.DataFrame(columns=["text_sha1", "outcome_true", "reason_true", "split_ok"])
    p.check_label_columns(table, "hand_labels")


def test_label_columns_reject_missing_split_ok():
    table = pd.DataFrame(columns=["text_sha1", "outcome_true", "reason_true"])
    with pytest.raises(ValueError, match="missing column"):
        p.check_label_columns(table, "hand_labels")


def test_label_columns_reject_split_ok_with_space_in_name():
    table = pd.DataFrame(columns=["text_sha1", "outcome_true", "reason_true", "split ok"])
    with pytest.raises(ValueError, match="missing column"):
        p.check_label_columns(table, "hand_labels")


def test_text_ok_is_true_when_facts_contain_no_ruling_words():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    awards["pre_decision_text"] = "The claim was rejected under clause 4.1."
    hand = _hand(("A", "Archit", "DISMISSED", "PED", "Y"))
    result = build(awards, hand=hand).iloc[0]
    assert bool(result["text_ok"]) is True


def test_text_ok_is_false_when_facts_say_complaint_is_dismissed():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    awards["pre_decision_text"] = "The complaint is dismissed."
    hand = _hand(("A", "Archit", "DISMISSED", "PED", "Y"))
    result = build(awards, hand=hand).iloc[0]
    assert bool(result["text_ok"]) is False


def test_text_ok_is_false_when_facts_contain_direction_to_pay():
    awards = _awards(("A", 2008, "header", "DISMISSED", "PED"))
    awards["pre_decision_text"] = "The insurer is directed to pay the claim."
    hand = _hand(("A", "Archit", "DISMISSED", "PED", "Y"))
    result = build(awards, hand=hand).iloc[0]
    assert bool(result["text_ok"]) is False
