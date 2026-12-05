"""Human-written tests for Phase 3 (features and evaluation). Written by Archit."""
import importlib.util
from pathlib import Path

import pandas as pd
import pytest

SRC = Path(__file__).parents[1] / "src" / "appealgraph"


def load(name):
    spec = importlib.util.spec_from_file_location(name, SRC / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {name}.py from {SRC}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


f = load("features")
e = load("evaluate")


APPROVED_FEATURES = [
    "insurer",
    "office",
    "period_year",
    "policy_category",
    "reason_true",
    "insurer_past_win_rate",
]


def _feature_awards(*rows):
    """Rows: (award_id, insurer, office, year, category, reason, date, target)."""
    return pd.DataFrame(
        [
            {
                "award_id": award_id,
                "insurer": insurer,
                "office": office,
                "period_year": year,
                "policy_category": category,
                "reason_true": reason,
                "award_date": date,
                "target": target,
            }
            for award_id, insurer, office, year, category, reason, date, target in rows
        ]
    )


def _row_awards(*rows):
    """Rows: (award_id, group, target, year_estimated)."""
    return pd.DataFrame(
        [
            {
                "award_id": award_id,
                "group": group,
                "target": target,
                "year_estimated": year_estimated,
            }
            for award_id, group, target, year_estimated in rows
        ]
    )


# A. Approved inputs: only the explicitly approved feature names are accepted.

def test_check_allowed_accepts_approved_insurer_and_office():
    f.check_allowed(["insurer", "office"])


@pytest.mark.parametrize(
    "columns",
    [["insurer", "post_decision_text"], ["claimed_amount_guess"], ["pre_decision_text"]],
)
def test_check_allowed_rejects_unapproved_or_leakage_prone_columns(columns):
    with pytest.raises(ValueError, match="not allowed"):
        f.check_allowed(columns)


# B. Building inputs: output must contain only the approved feature columns.

def test_build_features_returns_only_approved_columns_in_order():
    awards = _feature_awards(("A", "X", "North", 2008, "HEALTH", "PED", "2008-05-01", 1))
    awards["post_decision_text"] = "synthetic forbidden value"
    awards["outcome_true"] = "ALLOWED"
    result = f.build_features(awards)
    assert list(result.columns) == APPROVED_FEATURES


def test_build_features_replaces_blank_office_with_unknown():
    awards = _feature_awards(("A", "X", "", 2008, "HEALTH", "PED", "2008-05-01", 1))
    result = f.build_features(awards)
    assert result.loc[0, "office"] == "UNKNOWN"


def test_build_features_replaces_blank_reason_with_unknown():
    awards = _feature_awards(("A", "X", "North", 2008, "HEALTH", "", "2008-05-01", 1))
    result = f.build_features(awards)
    assert result.loc[0, "reason_true"] == "UNKNOWN"


# C. Insurer past win rate: strictly earlier dates, same insurer, binary outcomes only.

def test_past_win_rate_uses_only_strictly_earlier_cases_and_smoothing():
    awards = _feature_awards(
        ("A", "X", "N", 2005, "H", "PED", "2005-01-01", 1),
        ("B", "X", "N", 2006, "H", "PED", "2006-01-01", 0),
        ("C", "X", "N", 2007, "H", "PED", "2007-01-01", 1),
    )
    rates = f.insurer_past_win_rate(awards)
    assert list(rates) == pytest.approx([0.5, 2 / 3, 0.5])


def test_past_win_rate_does_not_count_same_day_awards():
    awards = _feature_awards(
        ("A", "X", "N", 2005, "H", "PED", "2005-01-01", 1),
        ("B", "X", "N", 2005, "H", "PED", "2005-01-01", 0),
    )
    rates = f.insurer_past_win_rate(awards)
    assert list(rates) == pytest.approx([0.5, 0.5])


def test_past_win_rate_does_not_mix_different_insurers():
    awards = _feature_awards(
        ("A", "Y", "N", 2005, "H", "PED", "2005-01-01", 1),
        ("B", "X", "N", 2006, "H", "PED", "2006-01-01", 0),
    )
    rates = f.insurer_past_win_rate(awards)
    assert rates.iloc[1] == pytest.approx(0.5)


def test_past_win_rate_does_not_use_future_cases_for_earlier_award():
    awards = _feature_awards(
        ("A", "X", "N", 2005, "H", "PED", "2005-01-01", 0),
        ("B", "X", "N", 2010, "H", "PED", "2010-01-01", 1),
    )
    rates = f.insurer_past_win_rate(awards)
    assert rates.iloc[0] == pytest.approx(0.5)


def test_past_win_rate_ignores_nonbinary_prior_targets():
    awards = _feature_awards(
        ("A", "X", "N", 2005, "H", "PED", "2005-01-01", ""),
        ("B", "X", "N", 2006, "H", "PED", "2006-01-01", 1),
    )
    rates = f.insurer_past_win_rate(awards)
    assert rates.iloc[1] == pytest.approx(0.5)


def test_past_win_rate_uses_undated_case_only_from_following_year():
    awards = _feature_awards(
        ("A", "X", "N", 2006, "H", "PED", "", 1),
        ("B", "X", "N", 2006, "H", "PED", "2006-06-01", 0),
        ("C", "X", "N", 2007, "H", "PED", "2007-03-01", 0),
    )
    rates = f.insurer_past_win_rate(awards)
    assert rates.iloc[1] == pytest.approx(0.5)
    assert rates.iloc[2] == pytest.approx(0.5)


# D. Picking rows: the test split is explicitly locked unless opted into.

def test_rows_for_train_keeps_binary_train_rows_including_estimated_years():
    awards = _row_awards(
        ("A", "train", 1, False),
        ("B", "train", 0, True),
        ("C", "val", 1, False),
        ("D", "train", "", False),
    )
    result = f.rows_for(awards, "train")
    assert set(result["award_id"]) == {"A", "B"}


def test_rows_for_val_excludes_estimated_years_and_nonbinary_targets():
    awards = _row_awards(
        ("A", "val", 1, False),
        ("B", "val", 0, True),
        ("C", "val", "", False),
        ("D", "train", 1, False),
    )
    result = f.rows_for(awards, "val")
    assert set(result["award_id"]) == {"A"}


def test_rows_for_refuses_test_split_by_default():
    awards = _row_awards(("A", "test", 1, False))
    with pytest.raises(ValueError, match="test"):
        f.rows_for(awards, "test")


def test_rows_for_allows_test_split_only_with_explicit_flag():
    awards = _row_awards(
        ("A", "test", 1, False),
        ("B", "test", 0, True),
        ("C", "test", "", False),
    )
    result = f.rows_for(awards, "test", allow_test=True)
    assert set(result["award_id"]) == {"A"}


def test_rows_for_never_returns_blank_target_rows():
    awards = _row_awards(
        ("A", "train", 1, False),
        ("B", "train", "", False),
        ("C", "val", "", False),
    )
    result = f.rows_for(awards, "train")
    assert "B" not in set(result["award_id"])


# E. Scores: verify metric calculations and deterministic bootstrap intervals.

def test_auroc_is_one_for_perfect_ranking():
    assert e.auroc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == pytest.approx(1.0)


def test_auroc_is_zero_for_completely_reversed_ranking():
    assert e.auroc([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]) == pytest.approx(0.0)


def test_auroc_refuses_single_class_labels():
    with pytest.raises(ValueError):
        e.auroc([1, 1, 1], [0.2, 0.5, 0.9])


def test_brier_score_is_zero_for_perfect_predictions():
    assert e.brier([1, 0], [1.0, 0.0]) == pytest.approx(0.0)


def test_brier_score_is_point_two_five_for_half_probability_predictions():
    assert e.brier([1, 0], [0.5, 0.5]) == pytest.approx(0.25)


def test_bootstrap_interval_contains_point_estimate_and_is_reproducible():
    y = [0, 1, 0, 1, 1, 0, 1, 0]
    probabilities = [0.2, 0.7, 0.4, 0.9, 0.6, 0.3, 0.8, 0.5]
    point = e.auroc(y, probabilities)
    low, high = e.bootstrap_interval(y, probabilities, e.auroc, n=200, seed=1)
    again = e.bootstrap_interval(y, probabilities, e.auroc, n=200, seed=1)
    assert low <= point <= high
    assert (low, high) == pytest.approx(again)


# F. Test-run log: create a new log, reject duplicate model entries, append others.

def test_log_test_run_creates_file_and_records_model_name(tmp_path):
    log = tmp_path / "test_runs.md"
    e.log_test_run(log, "model_a", {"auroc": 0.8})
    assert log.exists()
    assert "model_a" in log.read_text()


def test_log_test_run_refuses_duplicate_model_name_in_same_log(tmp_path):
    log = tmp_path / "test_runs.md"
    e.log_test_run(log, "model_a", {"auroc": 0.8})
    with pytest.raises(ValueError, match="already"):
        e.log_test_run(log, "model_a", {"auroc": 0.82})


def test_log_test_run_appends_different_model_names_to_same_file(tmp_path):
    log = tmp_path / "test_runs.md"
    e.log_test_run(log, "model_a", {"auroc": 0.8})
    e.log_test_run(log, "model_b", {"auroc": 0.85})
    content = log.read_text()
    assert "model_a" in content
    assert "model_b" in content

# G. Within-office AUROC: calculate within each office, skip single-class
# offices, and weight each eligible office by its number of awards.

def test_within_group_auroc_ranks_winners_correctly_within_each_office():
    y = [0, 1, 0, 1]
    probabilities = [0.1, 0.2, 0.8, 0.9]
    groups = ["A", "A", "B", "B"]
    assert e.within_group_auroc(y, probabilities, groups) == pytest.approx(1.0)


def test_within_group_auroc_skips_offices_with_only_one_class():
    y = [0, 1, 1, 1]
    probabilities = [0.1, 0.9, 0.95, 0.05]
    groups = ["A", "A", "B", "B"]
    assert e.within_group_auroc(y, probabilities, groups) == pytest.approx(1.0)


def test_within_group_auroc_weights_offices_by_number_of_awards():
    y = [0, 0, 1, 1, 0, 1]
    probabilities = [0.1, 0.2, 0.8, 0.9, 0.9, 0.1]
    groups = ["A", "A", "A", "A", "B", "B"]
    # Office A: AUROC 1.0 (4 awards); office B: AUROC 0.0 (2 awards).
    assert e.within_group_auroc(y, probabilities, groups) == pytest.approx(2 / 3)


# H. Practice split within the 2004–10 training period: 2004–08 is
# the early subset and 2009–10 is the late subset.

def test_split_train_by_year_separates_early_and_late_training_rows():
    rows = _row_awards(
        ("A", "train", 1, False),
        ("B", "train", 0, False),
        ("C", "train", 1, False),
        ("D", "train", 0, False),
    )
    rows["period_year"] = [2005, 2008, 2009, 2010]

    early, late = f.split_train_by_year(rows, 2008)

    assert set(early["award_id"]) == {"A", "B"}
    assert set(late["award_id"]) == {"C", "D"}


def test_split_train_by_year_rejects_validation_rows():
    rows = _row_awards(
        ("A", "train", 1, False),
        ("B", "val", 0, False),
    )
    rows["period_year"] = [2008, 2011]

    with pytest.raises(ValueError, match="train"):
        f.split_train_by_year(rows, 2008)

# I. Probability calibration: fitted adjustments should remain valid,
# preserve ordering, correct overconfidence, and match the observed average.

def test_fit_calibrator_outputs_probabilities_strictly_between_zero_and_one():
    p = [0.9, 0.8, 0.7, 0.6, 0.9, 0.8]
    y = [1, 0, 1, 0, 0, 1]
    cal = e.fit_calibrator(p, y)

    out = cal([0.01, 0.5, 0.99])

    assert all(0 < value < 1 for value in out)


def test_fit_calibrator_preserves_probability_order():
    p = [0.9, 0.8, 0.7, 0.6, 0.9, 0.8]
    y = [1, 0, 1, 0, 0, 1]
    cal = e.fit_calibrator(p, y)

    out = cal([0.2, 0.5, 0.8])

    assert out[0] < out[1] < out[2]


def test_fit_calibrator_pulls_overconfident_chances_toward_observed_rate():
    p = [0.8, 0.8, 0.8, 0.8]
    y = [1, 1, 0, 0]
    cal = e.fit_calibrator(p, y)

    out = cal([0.8])

    assert out[0] == pytest.approx(0.5, abs=0.01)


def test_fit_calibrator_average_matches_observed_win_rate():
    p = [0.9, 0.8, 0.7, 0.6, 0.9, 0.8]
    y = [1, 0, 1, 0, 0, 1]
    cal = e.fit_calibrator(p, y)

    out = cal(p)

    assert sum(out) / len(out) == pytest.approx(0.5, abs=0.01)

# J. Within-office variation: can a model rank cases inside one office?

def test_varies_within_groups_is_false_when_each_office_has_one_chance():
    p = [0.2, 0.2, 0.7, 0.7]
    groups = ["A", "A", "B", "B"]
    assert e.varies_within_groups(p, groups) is False


def test_varies_within_groups_is_true_when_an_office_has_different_chances():
    p = [0.2, 0.3, 0.7, 0.7]
    groups = ["A", "A", "B", "B"]
    assert e.varies_within_groups(p, groups) is True

