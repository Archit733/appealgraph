# Rules for this repository

These apply to every contributor, human or AI coding agent. `AGENTS.md` points here.

**Project context, decisions so far and the next tasks:** @docs/HANDOFF.md

## Team constraints

- Real data only; never generate synthetic data for training or evaluation.
- Ombudsman awards are the only labelled-case source. No paid APIs.
- Award text never goes to a hosted model; use a local model (Ollama) for any LLM step over award text.

## Leakage rules (non-negotiable)

1. Models only ever see `pre_decision_text` and structured fields known before the decision. Never `post_decision_text`, `outcome_guess`, `awarded_amount_guess`, or anything derived from them.
2. The ombudsman's cited clauses (from `post_decision_text`) are evaluation labels only. They are never retrieved, traversed or fed to a model at inference.
3. Splits are by award year: train 2004–2010, validation 2011–2012, test 2013–2014, shifted test 2016–2017. Never shuffle across years.
4. Deduplicate before splitting. No case number or near-duplicate may appear in two splits.
5. Features may use only information dated before the award (e.g. an insurer's historical win rate uses earlier awards only).
6. **Never touch the test sets** while developing. Tune on validation; evaluate on test once per reported model, and log that run.

## Data handling

- `data/` is git-ignored. Never commit PDFs, CSVs or text caches.
- Award text contains real names. Never paste rows into public issues, prompts to hosted models, or screenshots without redaction.

## Code

- Python 3.10+. Run `ruff check .` and `pytest -q` before pushing; CI runs both.
- Scripts run from the repo root (paths like `data/raw/` are relative to it).
- Any change to splitting, labelling or evaluation code needs a human-written test that pins its behaviour first.
- Record AI-agent-written code in `AI_USAGE.md` (what, which tool, how it was reviewed, bugs caught).

## Commands

```bash
pytest -q
ruff check .
python3 scripts/parse_synopses.py --sample
```
