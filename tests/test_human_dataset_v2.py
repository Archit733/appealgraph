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
    """Rows are (award_id, year, split_method, parser_outcome, parser_reason)."""
    return pd.DataFrame(
        [
            {
                "award_id": award_id,
                "text_sha1": f"hash-{award_id}",
                "period_year": str(year),
                "split_method": split_method,
                "outcome_guess": parser_outcome,
                "reason_guess": parser_reason,
            }
            for award_id, year, split_method, parser_outcome, parser_reason in rows
        ]
    )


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
    assert result["outcome_source"] == "hand"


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
