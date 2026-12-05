# Datasheet: Ombudsman health awards

## Dataset v2 (current, built 5 Dec 2026)

**File:** `data/awards_v4.csv` (private, not in git). **Built by:** `scripts/parse_synopses.py` v3.2, then `scripts/build_dataset_v2.py`.

4,764 health awards, one row per award. v2 adds one outcome and one reason per award, and records where each came from.

### Where the labels come from

Each label is picked from the first source that has an answer: shared final answer, then a person's hand label, then the local AI, then the parser. The build stops if two people, or two AI runs, disagree with nothing to settle it, or if any label matches no award.

| Source | Outcome | Reason |
|---|---|---|
| Shared final answer (Archit and Harsha settled together) | 30 | 30 |
| Hand (one person) | 225 | 225 |
| Local AI (qwen3.5:9b, on our own laptop) | 728 | 668 |
| Parser keywords | 3,667 | 2,901 |
| No label | 114 | 940 |

### How good the labels are

| Check | Result |
|---|---|
| Two people agree on outcome (kappa, shared 30) | 0.89 (target 0.7) |
| Two people agree on reason / on leaks | 0.48 / 0.47 (below target) |
| Parser, win vs loss (2004–2012 hand labels) | 91% (49/54) |
| Local AI, win vs loss (2004–2012 hand labels) | 91% (63/69) |
| Local AI on a blind 50 of its own 797 training labels | outcome 90%, reason 72% |
| Reasons, parser and AI | about 65–75%: treat as rough |

### New columns

- `outcome_true`, `reason_true`, with `outcome_source`, `reason_source` (`final`, `hand`, `ai`, `parser`, `none`).
- `split_ok`: Y or N where a person checked whether the facts part hides the ruling.
- `target`: 1 = win (allowed or partly allowed), 0 = loss (dismissed), blank = not used for outcome training.
- `group`: train 2004–10, val 2011–12, test 2013–14, shifted 2016–17, none.
- `text_ok`: the award may feed a text model: split at a heading, outcome not from the AI, a person marked the split Y, and no ruling words in the facts. **25 awards** (train 12, val 8, test 3, shifted 2). A heading split alone is not safe: hand checks found the ruling leaking in 9 of 35 heading-split awards.
- `year_estimated`: True when the award has a year but no award date, so the year was worked out rather than read. 162 awards.

### Wins and losses by group

| Group | Win | Loss | Not used |
|---|---|---|---|
| Train | 1,557 | 1,192 | 228 |
| Validation | 399 | 204 | 58 |
| Test | 190 | 603 | 12 |
| Shifted test | 114 | 45 | 1 |
| No group | 85 | 54 | 22 |

The test years are mostly losses (24% wins against 57% in training). Expect this shift to affect test scores.

### Known limits added in v2

1. **The ruling leaks into the facts** in about 30% of awards (hand check: hidden in 69%, target 98%). So the headline model uses structured fields only; text models use only `text_ok` awards, which leaves them very small until more awards are checked by hand.
2. **AI outcome labels** (728 awards, mostly 2004–10 awards the parser could not read) are about 90% right and are marked `ai`.
3. **Reason labels are rough:** people agree on only about half, and parser and AI are right on about 65–75%.

## Dataset v1 (1 Dec 2026, replaced by v2)

**Built:** 1 Dec 2026, `scripts/parse_synopses.py` v3 (v3.1 re-keys Kochi awards on complaint number; re-run before freezing v2).

## Source

- Public Insurance Ombudsman synopsis books on cioins.co.in, folders `GIC/mediclaim`, `GIC/groupmediclaim`, `GIC/overseasmediclaim`.
- 47 PDFs found by `scripts/probe_books.py`; 44 parsed; 3 scanned books skipped (no text layer).
- The awards archive page now redirects to the homepage, and recent awards are downloadable only by the complainant (OTP), so nothing after 2017 is publicly available.

## Contents

| Item | Value |
|---|---|
| Awards | 4,829 (4,764 health-related); 695 duplicates removed |
| Offices | 12 (Ahmedabad 1,443; Mumbai 665; Kochi 489; Kolkata 435; Delhi 360; Chennai 318; others smaller; 607 unknown) |
| Years | 2004–2014 continuous; 2015 missing; 160 awards in 2016–17 |
| Insurers | New India 1,453; United India 1,140; National 793; Oriental 744; private insurers about 13% |
| Field fill (health rows) | case ref 97%, insurer 99.9%, award date 93%, usable year 97%, claimed amount 26%, awarded amount 17% |
| Unsplit rows | 363 with no clean facts/decision split; excluded from training |

## Labels (v1 = heuristic guesses, not yet audited)

- `outcome_guess`: dismissed 1,791; allowed 1,382; partly allowed 472; unknown 1,026; others small.
- `reason_guess`: pre-existing disease 964; hospitalisation not needed 706; exclusion 443; reasonable and customary 424; waiting period 415; misrepresentation 324; documents 264; unknown 1,129.
- Phase 2 replaces these with audited labels and measured accuracy.

## Known limits

1. **Selection bias:** only disputes that reached the ombudsman.
2. **Author framing:** the facts are the ombudsman's own post-decision summary; framing may lean toward the outcome. Phase 3 compares a structured-fields-only model to measure this.
3. **Period:** 2004–2017 rules; not current regulation.
4. **Concentration:** four public-sector insurers make up 87%; Ahmedabad about 30%.
5. **Redaction:** complainant names are replaced with `[NAME]`; patient, doctor and hospital names may remain. Do not publish raw rows.
