# AI usage log

What AI tools wrote or changed, how it was checked, and what went wrong. Newest first.

| Date | Component | Tool | Human review / checks | Bugs found |
|---|---|---|---|---|
| 2026-12-05 | `varies_within_groups` in `src/appealgraph/evaluate.py`; `scripts/final_test_run.py` switched to it (from Harsha's review) | Claude | Archit wrote 2 tests first (both failed before); 168 tests pass. Dry run on 2011-12 gives the same numbers as before; the real test run refuses to run again | The old check compared the number of distinct chances with the number of offices, which could mislead in odd cases |
| 2026-12-05 | `src/appealgraph/finance/amounts.py` amounts-1.1; `scripts/extract_finance_amounts.py`; `scripts/review_finance_amounts.py`; `tests/test_amounts.py`; `docs/finance_amounts.md` | Claude | Harsha reviewed and adapted the AI-written regression tests. At the previous full-suite run: 230 passed; Ruff: all checks passed. Finance outputs regenerated and tracked with DVC. Completed the 100-record manual review: claimed precision 88.00% (22 Y, 3 N, 75 NA); awarded 100.00% (9 Y, 0 N, 91 NA); disputed 80.00% (8 Y, 2 N, 90 NA). All 100 reviewed awards fall within 2004–2012 (81 train, 19 validation). Rules frozen. Prior test-period exposure disclosed: A00131 and class-level counts across groups. | Dismissals are no monetary award, not zero; ex-gratia spacing, dotted complaint references and multi-complaint handling were addressed. Interest is not added to principal or percentage. Complaint segmentation remains unresolved. Manual-review precision measures value presence, not recall or full classification accuracy. |
| 2026-12-05 | `scripts/final_test_run.py` and the one-time final test run (`docs/test_runs.md`) | Claude | Dry run on 2011-12 first (nothing logged), then one real run, logged; the script and log refuse a second run. Within-office AUROC 2013-14 0.547 [0.463, 0.628], 2016-17 0.572 [0.459, 0.689]; chances far too hopeful on 2013-14 (67% predicted vs 20% real) | One stray line left in the script by Claude was removed before the dry run |
| 2026-12-05 | `scripts/leaky_text_upper_bound.py` (TF-IDF + logistic regression on the facts text, warning sign only) | Claude | Practice years only; refuses decision text, outcomes and amounts; split awards only. Within-office AUROC vs honest model: 2009-10 0.657 vs 0.605 (+0.05); 2011-12 0.667 vs 0.724 (-0.06); ranges overlap | None |
| 2026-12-05 | `fit_calibrator` in `src/appealgraph/evaluate.py`; calibrator check in `scripts/phase3_checks.py` | Claude | Archit wrote 4 tests first (all failed before); 166 tests pass. Practice check (train 2004-08, calibrate 2009-10, check 2011-12): average chance 75% → 73% vs real 63%, Brier 0.238 → 0.235 | None in code. Finding: a calibrator fitted on older years cannot fix a later shift in which awards the books printed |
| 2026-12-05 | `scripts/tune_logistic.py` (12 settings, chosen on practice exam 1 only) | Claude | Uses only tested pieces; exam 2 shown as a check, never used to choose; test years untouched. Chosen: with year, C=0.3; exam 1 within-office AUROC 0.600 → 0.618 | None. Noted that dropping the year looked better on exam 2 but was not chosen, to keep exam 2 independent |
| 2026-12-05 | `scripts/phase3_checks.py` (without AI labels, facts-only reasons, calibration table) | Claude | Uses only tested pieces plus scikit-learn's calibration_curve; practice years only. Results: AI labels and hand reasons change within-office AUROC by under 0.01; chances honest on 2009-10 but too hopeful on 2011-12 (77% predicted vs 63% real) | None |
| 2026-12-05 | `within_group_auroc`, `split_train_by_year`, `scripts/train_baselines.py` | Claude | Archit wrote 5 tests first (all failed before); 162 tests pass. Script run on practice years only (test years locked) | First run scored on 2011-12 only and looked like the models were worse than office-only; cause was book selection (Delhi and Kolkata books almost all wins in 2010-12, Ahmedabad 2012 mostly losses), so scoring moved to within-office AUROC. An exploratory check that also read test-year win rates was blocked by the safety system and redone on 2004-12 only |
| 2026-12-05 | `src/appealgraph/features.py`, `src/appealgraph/evaluate.py` (Phase 3 inputs, scores, test-run log) | Claude | Archit wrote `tests/test_human_phase3.py` (27 tests) first; none could run before; all pass now (157 total). (An earlier note here said 33 tests; that was Claude's miscount.) Tried on real data: 6 approved inputs, train 2,749, val 520, test locked | Claude's own spec gave a wrong expected value (2/3 instead of 0.5) for the undated-award test; Archit corrected the test before the code was written |
| 2026-12-05 | `scripts/build_dataset_v2.py`: `check_label_columns`, `text_ok` also needs no ruling words (from Harsha's second review) | Claude | Archit wrote 6 tests first (5 failed before); all 38 dataset tests pass. Rebuilt: text_ok 26 → 25 | Loader used to add a blank split_ok silently when the column was missing |
| 2026-12-05 | `scripts/build_dataset_v2.py` review changes (from Harsha's review): `final` source, `text_ok` needs a person's Y, unmatched-label and AI-clash checks, `year_estimated`; DVC setup; README, datasheet and handoff updates | Claude | Archit added 13 tests first (12 failed before the change); all 124 tests pass. Rebuilt on real data: text_ok 674 → 26, year_estimated 162, no unmatched labels, the 1 AI clash settled by a hand label | Review found that heading-split awards were wrongly assumed leak-free (9 of 35 checked leak) |
| 2026-12-05 | `scripts/build_dataset_v2.py` | Claude | Archit wrote `tests/test_human_dataset_v2.py` (19 tests) first; they failed with no builder, all pass now (111 total). Claude only fixed one blank line in the test file's imports. Run on the real data: 4,764 awards, labels from hand 255 / AI 728 / parser 3,667 / none 114 | First real run stopped correctly: 14 awards were in both AI label files (1 with a different outcome). Loader now keeps the audit-file answer; all 14 have hand labels, so final labels are unchanged |
| 2026-12-05 | `scripts/label_unknown_outcomes.py` | Claude | Only picks rows (training years, outcome UNKNOWN, split); labelling is the already-tested `label_with_local_llm.py` on local qwen3.5:9b. Archit hand-labelled a blind random 50 of the 797 without seeing AI labels: outcome 45/50 (90%, 79–96%), reason 33/46 (72%), split_ok 31/50 (62%) | No code bugs. Found that the AI misses most ruling leaks (caught 12 of 26), so its split_ok answer is not used to filter awards |
| 2026-12-04 | `scripts/leakage_checks.py` length probe v2; Claude's `tests/test_leakage_checks.py` updated | Claude | Archit wrote three length-probe tests first (office confound, real leak, test years ignored); the office test failed on v1 and passes on v2; Claude only moved one import line in Archit's file; 92 tests pass | v1 compared length alone and was fooled by office (AUROC 0.896). v2 compares office-only with office+length: real data gain -0.009 [-0.018, +0.001], at chance (parser-guess labels) |
| 2026-12-04 | `scripts/audit_report.py`; small edits to Archit's `tests/test_human_*.py` | Claude | Archit wrote the four `test_human_*` files; Claude wrote `audit_report.py` to pass them (6/6) and, at Archit's direction, sorted imports in two test files and changed one expected value so 2016-17 is excluded as agreed; 89 tests pass | First run: outcome accuracy parser 80%, local AI 78% (target 90%); split hidden 64% (target 98%); Archit's labels only, Harsha's pending |
| 2026-12-04 | `scripts/parse_synopses.py` v3.2 split fix, `tests/test_split.py` | Claude | Claude wrote the tests and the fix at Archit's request; the fix was made BEFORE any human-written test, which `CLAUDE.md` requires; human tests to be added. Rerun: ruling words in train+validation facts 470 → 217; none of Archit's 19 good splits changed; 4 of his 7 leaky awards still leak | Old walk-back stopped at the first ordinary sentence, leaving rulings in the facts; partly fixed |
| 2026-12-03 | `scripts/label_with_local_llm.py`, `tests/test_label_with_local_llm.py` | Claude | Claude wrote the tests before the code, at Archit's request, so they are not human-written as `CLAUDE.md` asks; runs only a local Ollama model; 100 audit awards labelled; compared with Archit's 30 hand labels (2004–2012): outcome agreed 16/22, reason 13/23; Archit's review pending | AI labels are not reliable enough to use unchecked |
| 2026-12-03 | `scripts/leakage_checks.py`, `tests/test_leakage_checks.py` | Claude | Claude wrote the tests before the code, at Archit's request, so they are not human-written as `CLAUDE.md` asks; Archit's review pending | Length check is confounded by office (validation win rates differ widely by office); passing tests did not catch it; fix pending |
| 2026-12-03 | `scripts/make_label_sheets.py` | Claude | Code style check passed; Claude checked row counts, shared rows, hidden guesses and matching text; no test of its own; human review pending | None so far |
| 2026-12-02 | `docs/HANDOFF.md`, team constraints in `CLAUDE.md` | Claude | Written from the planning chat; to be read by Archit | — |
| 2026-12-02 | Repo scaffold, `tests/test_parser.py`, CI workflow | Claude | Tests run locally (6 pass) | Test caught Kochi awards keyed on award no. instead of complaint no.; fixed in parser v3.1 |
| 2026-12-01 | `scripts/parse_synopses.py` v2 → v3 | Claude | Run on 3 real text caches; 15 outcome guesses spot-checked (13 right, 1 ambiguous, 1 correctly unknown); leakage scan of model inputs = 0 | v2 only handled one layout (lost ~2/3 of awards); dedupe collapsed all rows without a case no.; header lines attached to the wrong award |
| 2026-12-01 | `scripts/probe_books.py` | Claude | Run by Archit; found 47 PDFs | Archive page turned out to redirect home, so dropdown harvesting found nothing |
| 2026-12-01 | `scripts/download_books.py` (was `build_ombudsman_dataset.py`) | Claude | Run by Archit | Date regex took the last date on a line instead of the first; fixed before use |


## Finance development disclosure

The current Finance amount-extraction rules are frozen. Any future
changes must be developed using 2004–2012 records only.

Development involved six manually investigated awards and inspection
of binary target class counts across dataset groups. One manually
investigated award, A00131, belongs to the 2013 test period. This is
disclosed as prior test-period exposure; the test period is not claimed
to have been completely untouched.

Binary target counts inspected (non-missing targets):

| Group | Target 0 | Target 1 |
|---|---:|---:|
| Train | 1,192 | 1,557 |
| Validation | 204 | 399 |
| Test | 603 | 190 |
| Shifted | 45 | 114 |
| None | 54 | 85 |

The 100-record manual review used 81 training and 19 validation records;
all 100 matched awards fall within 2004–2012. Any future test-year
accuracy reporting must disclose the exposure and exclude A00131.
The exposed award ID is retained in the local, Git-ignored file
`data/finance/exposed_test_awards.txt`.
