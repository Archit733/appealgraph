# AI usage log

What AI tools wrote or changed, how it was checked, and what went wrong. Newest first.

| Date | Component | Tool | Human review / checks | Bugs found |
|---|---|---|---|---|
| 2026-12-02 | `docs/HANDOFF.md`, team constraints in `CLAUDE.md` | Claude | Written from the planning chat; to be read by Archit | — |
| 2026-12-02 | Repo scaffold, `tests/test_parser.py`, CI workflow | Claude | Tests run locally (6 pass) | Test caught Kochi awards keyed on award no. instead of complaint no.; fixed in parser v3.1 |
| 2026-12-01 | `scripts/parse_synopses.py` v2 → v3 | Claude | Run on 3 real text caches; 15 outcome guesses spot-checked (13 right, 1 ambiguous, 1 correctly unknown); leakage scan of model inputs = 0 | v2 only handled one layout (lost ~2/3 of awards); dedupe collapsed all rows without a case no.; header lines attached to the wrong award |
| 2026-12-01 | `scripts/probe_books.py` | Claude | Run by Archit; found 47 PDFs | Archive page turned out to redirect home, so dropdown harvesting found nothing |
| 2026-12-01 | `scripts/download_books.py` (was `build_ombudsman_dataset.py`) | Claude | Run by Archit | Date regex took the last date on a line instead of the first; fixed before use |
