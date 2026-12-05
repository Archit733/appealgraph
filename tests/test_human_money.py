"""Human-written tests for money_at_stake and its integrations."""
import importlib
import importlib.util
from pathlib import Path

import pandas as pd
import pytest


def _module(name):
    try:
        return importlib.import_module(f"appealgraph.{name}")
    except ImportError:
        root = Path(__file__).resolve().parents[1] / "src" / "appealgraph"
        path = root / f"{name}.py"
        if not path.exists():
            raise
        spec = importlib.util.spec_from_file_location(f"_human_{name}", path)
        module = importlib.util.module_from_spec(spec)
        assert spec and spec.loader
        spec.loader.exec_module(module)
        return module


@pytest.fixture
def money():
    return _module("money")


@pytest.fixture
def predict():
    return lambda claim: (0.6, 0.5, 0.7)


@pytest.fixture
def history():
    # Recovery share is deliberately absent: the implementation derives it
    # from awarded_inr / disputed_inr.
    return pd.DataFrame([
        {"award_id":"E1","award_date":"2009-01-01","outcome_true":"ALLOWED","awarded_inr":100000,"disputed_inr":100000,"review_required":False,"reason_true":"PED"},
        {"award_id":"E2","award_date":"2010-01-01","outcome_true":"PARTLY_ALLOWED","awarded_inr":50000,"disputed_inr":100000,"review_required":False,"reason_true":"WAIT"},
        {"award_id":"E3","award_date":"2010-03-01","outcome_true":"ALLOWED","awarded_inr":80000,"disputed_inr":100000,"review_required":False,"reason_true":"OTHER"},
        {"award_id":"E4","award_date":"2010-05-01","outcome_true":"PARTLY_ALLOWED","awarded_inr":20000,"disputed_inr":100000,"review_required":False,"reason_true":"OTHER"},
        {"award_id":"E5","award_date":"2012-01-01","outcome_true":"ALLOWED","awarded_inr":100000,"disputed_inr":100000,"review_required":False,"reason_true":"PED"},
        {"award_id":"E6","award_date":"2010-06-01","outcome_true":"DISMISSED","awarded_inr":0,"disputed_inr":100000,"review_required":False,"reason_true":"PED"},
        {"award_id":"E7","award_date":"2010-07-01","outcome_true":"ALLOWED","awarded_inr":70000,"disputed_inr":100000,"review_required":True,"reason_true":"PED"},
        {"award_id":"E8","award_date":"2010-08-01","outcome_true":"ALLOWED","awarded_inr":None,"disputed_inr":100000,"review_required":False,"reason_true":"PED"},
        {"award_id":"E9","award_date":None,"outcome_true":"ALLOWED","awarded_inr":90000,"disputed_inr":100000,"review_required":False,"reason_true":"PED"},
    ])


@pytest.fixture
def claim():
    return {"claim_date":"2011-06-01","reason":"PED","disputed_inr":50000}


def run_money(money, claim, history, predict, min_n=3, **kwargs):
    return money.money_at_stake(claim, history, predict, min_n=min_n, **kwargs)


def test_main_calculation_typical_share_and_earlier_count(money, claim, history, predict):
    result = run_money(money, claim, history, predict)
    assert result["typical_recovery"] == pytest.approx(0.65)
    assert result["n_earlier"] == 4


def test_main_calculation_expected_low_and_high_payout(money, claim, history, predict):
    result = run_money(money, claim, history, predict)
    assert result["expected_payout"] == pytest.approx(19500)
    assert result["low"] == pytest.approx(16250)
    assert result["high"] == pytest.approx(22750)


def test_output_repeats_disputed_amount_and_central_chance(money, claim, history, predict):
    result = run_money(money, claim, history, predict)
    assert result["disputed_inr"] == 50000
    assert result["chance"] == pytest.approx(0.6)


def test_only_strictly_earlier_awards_count(money, history, predict):
    claim = {"claim_date":"2010-03-01","reason":"PED","disputed_inr":50000}
    result = run_money(money, claim, history, predict, min_n=2)
    assert result["n_earlier"] == 2
    assert result["typical_recovery"] == pytest.approx(0.75)


def test_later_awards_never_enter_history(money, claim, history, predict):
    result = run_money(money, claim, history, predict)
    assert result["n_earlier"] == 4
    assert result["typical_recovery"] == pytest.approx(0.65)
    assert result["typical_recovery"] != pytest.approx(0.7)


def test_each_skip_rule_independently_and_string_false_is_false(money, claim, history, predict):
    # Repair one skipped award at a time: it should start counting (4 -> 5).
    for award_id, column, value in [
        ("E7", "review_required", False),
        ("E8", "awarded_inr", 80000),
        ("E9", "award_date", "2009-06-01"),
    ]:
        altered = history.copy(deep=True)
        altered.loc[altered.award_id == award_id, column] = value
        assert run_money(money, claim, altered, predict)["n_earlier"] == 5, award_id
    altered = history.copy(deep=True)
    altered.loc[altered.award_id == "E6", "outcome_true"] = "ALLOWED"
    altered.loc[altered.award_id == "E6", "awarded_inr"] = 60000
    assert run_money(money, claim, altered, predict)["n_earlier"] == 5, "E6"
    altered = history.copy(deep=True)
    altered["review_required"] = altered["review_required"].astype(object)
    altered.loc[altered.award_id == "E7", "review_required"] = "False"
    assert run_money(money, claim, altered, predict)["n_earlier"] == 5


def test_insufficient_earlier_history_returns_no_estimate(money, history, predict):
    claim = {"claim_date":"2009-01-15","reason":"PED","disputed_inr":50000}
    result = run_money(money, claim, history, predict)
    assert result["n_earlier"] == 1
    assert result["typical_recovery"] is None
    assert result["expected_payout"] is None
    assert "not enough earlier awards" in result["note"].lower()


def test_missing_disputed_amount_is_graceful(money, history, predict):
    claim = {"claim_date":"2011-06-01","reason":"PED"}
    result = run_money(money, claim, history, predict)
    assert result["expected_payout"] is None
    assert "no disputed amount" in result["note"].lower()
    assert result["typical_recovery"] == pytest.approx(0.65)


@pytest.mark.parametrize("amount", [-5, 0, "abc"])
def test_invalid_disputed_amounts_raise_value_error(money, claim, history, predict, amount):
    with pytest.raises(ValueError):
        run_money(money, {**claim, "disputed_inr":amount}, history, predict)


def test_test_years_are_locked_unless_allow_test(money, history, predict):
    claim = {"claim_date":"2013-02-01","reason":"PED","disputed_inr":50000}
    with pytest.raises(ValueError):
        run_money(money, claim, history, predict)
    assert isinstance(run_money(money, claim, history, predict, allow_test=True), dict)


def test_output_has_exactly_nine_public_keys(money, claim, history, predict):
    result = run_money(money, claim, history, predict)
    assert set(result) == {
        "disputed_inr","chance","low","high","typical_recovery",
        "n_earlier","expected_payout","note","warning",
    }


def test_warning_mentions_costs_and_interest(money, claim, history, predict):
    warning = (run_money(money, claim, history, predict)["warning"] or "").lower()
    assert "costs" in warning
    assert "interest" in warning


def test_loader_joins_on_award_id_and_reads_false_text(money, tmp_path):
    awards = pd.DataFrame([
        {"award_id": "E1", "award_date": "2009-01-01", "outcome_true": "ALLOWED", "reason_true": "PED"},
        {"award_id": "E2", "award_date": "2010-01-01", "outcome_true": "PARTLY_ALLOWED", "reason_true": "WAIT"},
        {"award_id": "E3", "award_date": "2010-02-01", "outcome_true": "ALLOWED", "reason_true": "PED"},
    ])
    finance = tmp_path / "finance_amounts.csv"
    pd.DataFrame([
        {"award_id": "E1", "awarded_inr": "100000", "disputed_inr": "100000", "review_required": "False"},
        {"award_id": "E2", "awarded_inr": "50000", "disputed_inr": "100000", "review_required": "True"},
    ]).to_csv(finance, index=False)
    joined = money.load_money_history(awards, finance).set_index("award_id")
    assert set(joined.index) == {"E1", "E2"}
    assert joined.loc["E1", "awarded_inr"] == 100000
    assert not joined.loc["E1", "review_required"]
    assert joined.loc["E2", "review_required"]


def test_money_tool_does_not_change_the_four_of_five_rule(money, history, predict):
    assistant = _module("assistant")
    claim = {"claim_date": "2011-06-01", "reason": "PED", "insurer": "X", "office": "Y",
             "facts": "short description", "disputed_inr": 50000}

    def run(outcomes):
        cases = [{"award_id": f"A0000{i}", "outcome": o, "why": "same reason"}
                 for i, o in enumerate(outcomes, start=1)]
        tools = {"similar_cases": lambda c: cases,
                 "money_at_stake": lambda c: money.money_at_stake(c, history, predict, min_n=3)}
        replies = iter([{"tool": "similar_cases"}, {"tool": "money_at_stake"}])
        def llm(messages):
            return next(replies, {"answer": "Summary.", "recommendation": "settle"})
        return assistant.answer_claim(claim, tools, llm)

    won4 = run(["ALLOWED", "ALLOWED", "ALLOWED", "PARTLY_ALLOWED", "DISMISSED"])
    assert "money_at_stake" in won4["tool_calls"]
    assert won4["recommendation"] == "settle"
    won3 = run(["ALLOWED", "ALLOWED", "ALLOWED", "DISMISSED", "DISMISSED"])
    assert won3["recommendation"] == "pass to a human"


def _loader_awards():
    return pd.DataFrame([
        {"award_id": "E1", "award_date": "2009-01-01", "outcome_true": "ALLOWED", "reason_true": "PED"},
        {"award_id": "E2", "award_date": "2010-01-01", "outcome_true": "PARTLY_ALLOWED", "reason_true": "WAIT"},
    ])


def _loader_finance(tmp_path, include_version=True):
    rows = [
        {"award_id": "E1", "awarded_inr": 100000, "disputed_inr": 100000, "review_required": False},
        {"award_id": "E2", "awarded_inr": 50000, "disputed_inr": 100000, "review_required": False},
    ]
    finance = pd.DataFrame(rows)
    if include_version:
        finance["source_dataset_md5"] = "aaa"
    path = tmp_path / "finance_versioned.csv"
    finance.to_csv(path, index=False)
    return path


def test_loader_rejects_awards_finance_version_mismatch(money, tmp_path):
    finance = _loader_finance(tmp_path)
    with pytest.raises(ValueError, match="rebuild"):
        money.load_money_history(_loader_awards(), finance, awards_md5="bbb")


def test_loader_accepts_matching_awards_finance_versions(money, tmp_path):
    finance = _loader_finance(tmp_path)
    joined = money.load_money_history(_loader_awards(), finance, awards_md5="aaa")
    assert set(joined["award_id"]) == {"E1", "E2"}


def test_loader_rejects_missing_finance_version(money, tmp_path):
    finance = _loader_finance(tmp_path, include_version=False)
    with pytest.raises(ValueError):
        money.load_money_history(_loader_awards(), finance, awards_md5="aaa")


def test_zero_awarded_amount_is_excluded_from_recovery_median(money, claim, history, predict):
    altered = history.copy(deep=True)
    altered.loc[altered.award_id == "E1", "awarded_inr"] = 0
    result = run_money(money, claim, altered, predict)
    assert result["n_earlier"] == 3
    assert result["typical_recovery"] == pytest.approx(0.5)
