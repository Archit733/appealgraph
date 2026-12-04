# AI usage log

What AI tools wrote or changed, how it was checked, and what went wrong. Newest first.

| Date | Component | Tool | Human review / checks | Bugs found |
|---|---|---|---|---|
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
