# AppealGraph

Predicting how India's Insurance Ombudsman rules on rejected health-insurance claims, and explaining why, using real public awards, a time-aware knowledge graph and tool-using agents.

**Course:** AI in Practice 2, Plaksha University
**Team:** Archit Bhatia (healthcare), Sri Harsha Reddy Sagili (finance)

## The problem

An insurer's grievance cell (or a TPA's claims-quality team) needs to know which of its claim rejections an ombudsman would overturn, and why, before a complaint escalates. For each rejected claim, AppealGraph returns:

- the likely ombudsman outcome, with calibrated uncertainty
- the policy clauses and regulations in force on that date, and similar past awards
- expected exposure in today's rupees
- a recommendation: settle, stand firm, or escalate to a human

It is decision support built on 2004–2017 precedent, not advice on today's rules; the drift study measures how fast that precedent goes stale.

## Data

4,829 awards (4,764 health-related) parsed from 44 public Insurance Ombudsman synopsis books on cioins.co.in: 12 offices, 2004–2014 continuous plus 160 awards from 2016–17. See [`docs/datasheet.md`](docs/datasheet.md).

**Current dataset: v2** (`data/awards_v4.csv`), with one checked outcome and reason per award and where each label came from.

Data is **not** in git. Labels and datasets are versioned with DVC in a private Google Drive folder shared within the team. The 48 source PDFs are a plain folder there (`raw_pdfs/`); copy them into `data/raw/`. To get the rest: install Google Drive for desktop, add the shared folder to My Drive, then

```bash
pip install -r requirements-dev.txt
dvc remote add --local -d gdrive "<your Google Drive path>/My Drive/AppealGraph-private/dvc-store"
dvc pull
```

## Reproduce the dataset

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python3 scripts/probe_books.py                 # find surviving books -> data/pdf_urls.csv (5-10 min)
python3 scripts/download_books.py download     # -> data/raw/*.pdf
python3 scripts/parse_synopses.py --sample     # -> data/awards_v3.csv + data/audit_sample.csv
python3 scripts/build_dataset_v2.py            # + hand / local-AI labels in data/audit -> data/awards_v4.csv
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
ruff check .
```

## Phases

| # | Phase | Status |
|---|---|---|
| 0 | Setup (repo, CI, DVC) | Done |
| 1 | Data acquisition and parsing | Done (parser v3.2) |
| 2 | Labels and leakage audit | Done: dataset v2, [`docs/labelling_guide.md`](docs/labelling_guide.md) |
| 3 | Classical baselines (incl. conservative-model comparison) | Done: [`docs/model_card.md`](docs/model_card.md) |
| 4 | Knowledge graph and retrieval | Done: [`docs/search_card.md`](docs/search_card.md), [`docs/rules_sources.md`](docs/rules_sources.md) |
| 5 | Agents and MCP tools | Done: one assistant with tools, [`docs/assistant_card.md`](docs/assistant_card.md) (money tool after Phase 6) |
| 6 | Finance layer | Started (Harsha) |
| 7 | Productionise (containers, CI eval gate, tracing, local LLM) | Done: [`docs/operations_card.md`](docs/operations_card.md), [`docs/release_guide.md`](docs/release_guide.md) |
| 8 | Drift study and handover | |

Splits (by award year): train 2004–2010 (grouped 5-fold CV by office), validation 2011–2012, test 2013–2014, shifted test 2016–2017.

## Repository layout

```
scripts/      data acquisition and parsing
src/appealgraph/   library code (models, graph, agents) as phases land
tests/        unit tests; CI runs these on every push
notebooks/    exploration only; nothing here is imported
docs/         datasheet, model cards, reports
data/         local only, git-ignored; versioned with DVC (only small .dvc receipt files are in git)
```

See `CLAUDE.md` for the rules every contributor (human or AI coding agent) follows.
