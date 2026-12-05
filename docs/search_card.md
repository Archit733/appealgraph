# Search card: finding similar earlier awards (Phase 4)

## In one line

For a rejected claim, the search finds earlier Ombudsman awards that are likely relevant. **Graph search**, which follows the clause and reason the insurer cited, found relevant earlier awards most often, but few test-year rulings cite a clause, so the test results are uncertain.

## What it does

| Method | How it ranks earlier awards | Code |
|---|---|---|
| Keyword (baseline) | Shared words in the facts part (word weights learned from earlier awards only) | `search.keyword_search` |
| Meaning | Closeness in meaning of the facts, using `nomic-embed-text` on this laptop | `search.meaning_search` |
| Hybrid | Keyword and meaning lists merged (reciprocal rank fusion) | `search.hybrid_search` |
| **Graph** | Shared links: clause cited by the insurer 3 points, reason 2, insurer 1, office 1; then more recent first | `search.graph_search` |

Plus `search.clause_wording`: a clause's wording for one insurer on one date, or nothing if no version is known for that date.

**Scope decision:** only hybrid and graph are compared; meaning search is built as half of hybrid but not scored alone. Keyword is the baseline.

## Safety rules (each pinned by tests written by Archit first)

- **Earlier awards only.** A dated award counts only if decided strictly before the query date; an undated award only from the next year.
- **Facts only.** Search never reads the decision part; asking it to raises an error.
- **The Ombudsman's cited clause** (`clauses_in_decision`) is never searched or shown. It is used only to score the search.
- **Local models only.** The embedding function refuses any host other than this laptop and any cloud model. Future awards' text is never even sent to the model.
- **Period-correct wording.** A clause version is used only for dates when it was in force, for that insurer. Newer wording is never borrowed for older awards.

Tests: `tests/test_human_search.py` (31), `tests/test_human_clauses.py` (13).

## How it was tested

- **Score:** do the top 5 results include an earlier award whose facts cite the clause the Ombudsman cited?
- **Practice (2011–12):** all choices were made here.
- **Test (2013–14, 2016–17):** run once, logged in `docs/test_runs.md`.

## Results

| Search | Practice 2011–12 (83) | Test 2013–14 (27) | Test 2016–17 (14) |
|---|---|---|---|
| Random 5 earlier awards | 22% [14–32] | 26% [13–45] | 43% [21–67] |
| Keyword | 39% [29–49] | 33% [19–52] | 29% [12–55] |
| Hybrid | 41% [31–52] | 26% [13–45] | 29% [12–55] |
| **Graph** | **77% [67–85]** | **44% [28–63]** | **50% [27–73]** |

Numbers in brackets are 95% ranges (Wilson).

## What the results mean

1. **Graph's lead comes mostly from the insurer's clause.** On practice years, where the facts name a clause, graph scores 86% against hybrid's 40%; the Ombudsman cites one of the insurer's clauses 91% of the time. Without a named clause, graph leads only slightly (56% vs 44%, 25 awards). The insurer's clause is in the rejection letter, so using it is fair.
2. **Meaning search added little.** Hybrid is no better than keyword.
3. **The test years are uncertain.** Only 41 test awards have a clause in the ruling; the ranges are wide and overlap with random.

## Limits

1. **The score needs the Ombudsman to cite a clause**, which only about 14% of rulings do. Relevance on other grounds (same illness, same kind of dispute) is not measured.
2. **The facts part is written after the decision**, and the ruling leaks into it in about 30% of awards. Text search on facts can partly match on that leak.
3. **Pre-2012 policy wording was not found** (see `docs/rules_sources.md`); for those awards only the clause meaning and wording quoted inside awards are available.
4. **Book selection** changes which awards exist in each period (see `docs/model_card.md`).
5. **Clause numbers can change meaning between policy versions** (chapter 2 and 5 numbers do; chapter 4 exclusions agree in the versions we have). Graph search links on the number only, so a chapter-2 or chapter-5 match across periods may not be the same rule.

## How to use it (Phase 5)

- **Do** show graph-search results first, with the shared links that put each award there ("same clause 4.1, same reason").
- **Do** show hybrid results as a second list, for claims whose facts name no clause.
- **Do** show clause wording only from `clause_wording` for the claim's date; say "wording not found for this period" otherwise.
- **Don't** present earlier outcomes as a prediction for this claim. They are examples, not a forecast.
