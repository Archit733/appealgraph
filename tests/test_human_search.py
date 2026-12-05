"""Human-written tests for temporal award search and clause wording."""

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


s = load("search")


def _awards(*rows):
    """Rows: (award_id, award_date, period_year, pre_decision_text)."""
    return pd.DataFrame(
        rows,
        columns=["award_id", "award_date", "period_year", "pre_decision_text"],
    )


# A. Only earlier cases


def test_earlier_awards_excludes_same_day_and_future_awards():
    awards = _awards(
        ("A", "2008-01-01", 2008, "facts A"),
        ("B", "2008-06-01", 2008, "facts B"),
        ("C", "2009-01-01", 2009, "facts C"),
    )

    result = s.earlier_awards(awards, "2008-06-01")

    assert set(result["award_id"]) == {"A"}


def test_earlier_awards_excludes_undated_award_during_its_own_year():
    awards = _awards(("D", None, 2008, "facts D"))

    result = s.earlier_awards(awards, "2008-12-01")

    assert set(result["award_id"]) == set()


def test_earlier_awards_includes_undated_award_from_next_year():
    awards = _awards(("D", None, 2008, "facts D"))

    result = s.earlier_awards(awards, "2009-02-01")

    assert set(result["award_id"]) == {"D"}


# B. Keyword search over facts only


def test_keyword_search_includes_matching_earlier_award_not_future_award():
    sentence = "pre-existing diabetes excluded under clause 4.1"
    awards = _awards(
        ("E", "2007-01-01", 2007, sentence),
        ("F", "2010-01-01", 2010, sentence),
    )

    result = s.keyword_search(sentence, awards, "2009-01-01")

    assert "E" in result
    assert "F" not in result


def test_keyword_search_ranks_most_similar_facts_first():
    awards = _awards(
        ("G", "2006-01-01", 2006, "claim for diabetes treatment rejected as pre-existing disease"),
        ("H", "2006-02-01", 2006, "cataract surgery rejected under waiting period"),
    )

    result = s.keyword_search("pre-existing diabetes", awards, "2009-01-01")

    assert result[0] == "G"


def test_keyword_search_respects_k_limit():
    awards = _awards(
        ("A", "2005-01-01", 2005, "diabetes treatment claim"),
        ("B", "2006-01-01", 2006, "cataract surgery claim"),
        ("C", "2007-01-01", 2007, "heart treatment claim"),
        ("D", "2008-01-01", 2008, "accident injury claim"),
        ("E", "2008-02-01", 2008, "hospitalisation claim"),
    )

    result = s.keyword_search("claim treatment", awards, "2009-01-01", k=2)

    assert len(result) == 2


def test_keyword_search_rejects_decision_text_column():
    awards = _awards(
        ("A", "2005-01-01", 2005, "facts about a claim"),
    )
    awards["post_decision_text"] = "decision wording"

    with pytest.raises(ValueError, match="decision"):
        s.keyword_search(
            "claim",
            awards,
            "2009-01-01",
            text_column="post_decision_text",
        )


# C. Clause wording as of a particular date and insurer


@pytest.fixture
def clause_table():
    return pd.DataFrame(
        [
            {
                "clause": "4.1",
                "insurer": "ORIENTAL",
                "valid_from": "2013-04-01",
                "valid_to": "2015-03-31",
                "wording": "version A",
            },
            {
                "clause": "4.1",
                "insurer": "ORIENTAL",
                "valid_from": "2015-04-01",
                "valid_to": None,
                "wording": "version B",
            },
        ]
    )


def test_clause_wording_returns_version_in_force_on_date(clause_table):
    assert s.clause_wording(clause_table, "4.1", "ORIENTAL", "2014-06-01") == "version A"


def test_clause_wording_returns_current_version_after_change(clause_table):
    assert s.clause_wording(clause_table, "4.1", "ORIENTAL", "2016-01-01") == "version B"


def test_clause_wording_returns_none_before_first_version(clause_table):
    assert s.clause_wording(clause_table, "4.1", "ORIENTAL", "2010-01-01") is None


def test_clause_wording_does_not_borrow_another_insurers_version(clause_table):
    assert s.clause_wording(clause_table, "4.1", "NEW INDIA", "2014-06-01") is None

# D. Meaning search with a deterministic fake embedding model


def fake_embed(texts):
    table = {
        "query": [1, 0],
        "close": [0.9, 0.1],
        "far": [0, 1],
    }
    return [table[text] for text in texts]


def test_meaning_search_excludes_future_awards():
    awards = _awards(
        ("E", "2007-01-01", 2007, "close"),
        ("F", "2010-01-01", 2010, "close"),
    )

    result = s.meaning_search("query", awards, "2009-01-01", fake_embed)

    assert "E" in result
    assert "F" not in result


def test_meaning_search_ranks_closest_award_first():
    awards = _awards(
        ("G", "2006-01-01", 2006, "close"),
        ("H", "2006-02-01", 2006, "far"),
    )

    result = s.meaning_search("query", awards, "2009-01-01", fake_embed)

    assert result[0] == "G"


def test_meaning_search_respects_k_limit():
    awards = _awards(
        ("A", "2005-01-01", 2005, "close"),
        ("B", "2006-01-01", 2006, "far"),
        ("C", "2007-01-01", 2007, "close"),
    )

    result = s.meaning_search("query", awards, "2009-01-01", fake_embed, k=2)

    assert len(result) == 2


def test_meaning_search_rejects_decision_text_column():
    awards = _awards(
        ("A", "2005-01-01", 2005, "close"),
    )
    awards["post_decision_text"] = "far"

    with pytest.raises(ValueError, match="decision"):
        s.meaning_search(
            "query",
            awards,
            "2009-01-01",
            fake_embed,
            text_column="post_decision_text",
        )


def test_meaning_search_never_sends_future_text_to_the_model():
    seen = []

    def recording_embed(texts):
        seen.extend(texts)
        return fake_embed(texts)

    awards = _awards(
        ("E", "2007-01-01", 2007, "close"),
        ("F", "2010-01-01", 2010, "far"),
    )

    s.meaning_search("query", awards, "2009-01-01", recording_embed)

    assert "far" not in seen

# E. Local-only embedding safety


def test_ollama_embedder_refuses_non_local_host_and_cloud_model():
    with pytest.raises(ValueError):
        s.ollama_embedder("nomic-embed-text", "http://example.com:11434")
    with pytest.raises(ValueError):
        s.ollama_embedder("gpt-oss:20b-cloud", "http://127.0.0.1:11434")

# F. Hybrid search: merge keyword and meaning rankings


def hybrid_embed(texts):
    table = {
        "diabetes pre-existing": [1, 0],
        "diabetes pre-existing claim": [0.9, 0.1],
        "heart surgery": [0.95, 0.05],
        "diabetes": [0, 1],
        "cataract waiting": [0, 1],
    }
    return [table[text] for text in texts]


def test_hybrid_search_excludes_future_awards():
    awards = _awards(
        ("E", "2007-01-01", 2007, "diabetes pre-existing claim"),
        ("F", "2010-01-01", 2010, "diabetes pre-existing claim"),
    )

    result = s.hybrid_search(
        "diabetes pre-existing", awards, "2009-01-01", embed=hybrid_embed
    )

    assert "E" in result
    assert "F" not in result


def test_hybrid_search_ranks_award_found_high_by_both_methods_first():
    awards = _awards(
        ("G", "2006-01-01", 2006, "diabetes pre-existing claim"),
        ("H", "2006-02-01", 2006, "cataract waiting"),
    )

    result = s.hybrid_search(
        "diabetes pre-existing", awards, "2009-01-01", embed=hybrid_embed
    )

    assert result[0] == "G"


def test_hybrid_search_includes_awards_found_by_either_method():
    awards = _awards(
        ("M", "2006-01-01", 2006, "heart surgery"),
        ("K", "2006-02-01", 2006, "diabetes"),
    )

    result = s.hybrid_search(
        "diabetes pre-existing", awards, "2009-01-01", embed=hybrid_embed
    )

    assert "M" in result
    assert "K" in result


def test_hybrid_search_rejects_decision_text_column():
    awards = _awards(
        ("A", "2006-01-01", 2006, "diabetes pre-existing claim"),
    )
    awards["post_decision_text"] = "cataract waiting"

    with pytest.raises(ValueError, match="decision"):
        s.hybrid_search(
            "diabetes pre-existing",
            awards,
            "2009-01-01",
            embed=hybrid_embed,
            text_column="post_decision_text",
        )


def test_hybrid_search_respects_k_limit():
    awards = _awards(
        ("A", "2006-01-01", 2006, "diabetes pre-existing claim"),
        ("B", "2006-02-01", 2006, "heart surgery"),
        ("C", "2006-03-01", 2006, "diabetes"),
    )

    result = s.hybrid_search(
        "diabetes pre-existing", awards, "2009-01-01", embed=hybrid_embed, k=2
    )

    assert len(result) == 2


# G. Graph search: rank earlier cases by shared links, not text

def _graph_awards(*rows):
    """Build graph-search fixtures.

    Each row is:
    (award_id, award_date, insurer, office, reason_true,
     clauses_in_facts, clauses_in_decision)
    """
    return pd.DataFrame(
        [
            {
                "award_id": award_id,
                "award_date": award_date,
                "period_year": int(award_date[:4]),
                "insurer": insurer,
                "office": office,
                "reason_true": reason,
                "clauses_in_facts": clauses_facts,
                "clauses_in_decision": clauses_decision,
            }
            for (
                award_id,
                award_date,
                insurer,
                office,
                reason,
                clauses_facts,
                clauses_decision,
            ) in rows
        ]
    )


GRAPH_QUERY = {
    "insurer": "NEW INDIA",
    "office": "MUMBAI",
    "reason_true": "PED",
    "clauses_in_facts": "4.1",
}


def test_graph_search_excludes_awards_on_or_after_cutoff():
    awards = _graph_awards(
        ("E", "2007-01-01", "NEW INDIA", "MUMBAI", "PED", "4.1", ""),
        ("F", "2010-01-01", "NEW INDIA", "MUMBAI", "PED", "4.1", ""),
    )
    result = s.graph_search(GRAPH_QUERY, awards, "2009-01-01")
    assert "E" in result
    assert "F" not in result


def test_graph_search_clause_match_outweighs_insurer_match():
    awards = _graph_awards(
        ("A", "2006-01-01", "ORIENTAL", "DELHI", "WAIT", "4.1", ""),
        ("B", "2006-02-01", "NEW INDIA", "DELHI", "WAIT", "", ""),
    )
    result = s.graph_search(GRAPH_QUERY, awards, "2009-01-01")
    assert result[0] == "A"


def test_graph_search_more_shared_links_get_higher_rank():
    awards = _graph_awards(
        ("C", "2006-01-01", "ORIENTAL", "DELHI", "PED", "4.1", ""),
        ("D", "2006-02-01", "ORIENTAL", "DELHI", "WAIT", "4.1", ""),
    )
    result = s.graph_search(GRAPH_QUERY, awards, "2009-01-01")
    assert result[0] == "C"


def test_graph_search_omits_awards_with_no_shared_links():
    awards = _graph_awards(
        ("G", "2006-01-01", "ORIENTAL", "DELHI", "WAIT", "4.3", ""),
    )
    result = s.graph_search(GRAPH_QUERY, awards, "2009-01-01")
    assert "G" not in result


def test_graph_search_never_uses_ombudsman_decision_clause():
    awards = _graph_awards(
        ("X", "2006-01-01", "ORIENTAL", "DELHI", "WAIT", "", "4.1"),
    )
    result = s.graph_search(GRAPH_QUERY, awards, "2009-01-01")
    assert "X" not in result


def test_graph_search_matches_any_clause_in_query_list():
    query = {
        **GRAPH_QUERY,
        "clauses_in_facts": "4.1;4.3",
    }
    awards = _graph_awards(
        ("E2", "2006-01-01", "ORIENTAL", "DELHI", "WAIT", "4.3", ""),
    )
    result = s.graph_search(query, awards, "2009-01-01")
    assert "E2" in result


def test_graph_search_breaks_equal_score_ties_by_recency():
    awards = _graph_awards(
        ("P", "2006-01-01", "ORIENTAL", "DELHI", "WAIT", "4.1", ""),
        ("Q", "2007-01-01", "ORIENTAL", "DELHI", "WAIT", "4.1", ""),
    )
    result = s.graph_search(GRAPH_QUERY, awards, "2009-01-01")
    assert result[0] == "Q"


def test_graph_search_does_not_count_blank_values_as_shared_links():
    query = {
        "insurer": "NEW INDIA",
        "office": "MUMBAI",
        "reason_true": "",
        "clauses_in_facts": "4.1",
    }
    awards = _graph_awards(
        ("R", "2006-01-01", "ORIENTAL", "DELHI", "", "", ""),
    )
    result = s.graph_search(query, awards, "2009-01-01")
    assert "R" not in result


def test_graph_search_respects_k_limit():
    awards = _graph_awards(
        ("A", "2006-01-01", "ORIENTAL", "DELHI", "WAIT", "4.1", ""),
        ("B", "2006-02-01", "ORIENTAL", "DELHI", "WAIT", "4.1", ""),
        ("C", "2006-03-01", "ORIENTAL", "DELHI", "WAIT", "4.1", ""),
    )
    result = s.graph_search(GRAPH_QUERY, awards, "2009-01-01", k=2)
    assert len(result) == 2
