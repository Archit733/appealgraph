# Project handoff: everything decided so far

Context for any AI coding agent (or new teammate) picking up AppealGraph. Written 2 Dec 2026 at the end of the planning and data phase, which happened in a Claude chat. Read this before doing anything; `CLAUDE.md` holds the rules.

## Who and what

- **Team:** Archit Bhatia (healthcare lead, GitHub Archit733) and Sri Harsha Reddy Sagili (finance lead, GitHub 23f2005056).
- **Course:** AI in Practice 2, Plaksha University. The project must exercise the whole deployment syllabus: splits, CV, metrics, tuning, leakage; packaging and serving; drift, monitoring, versioning; service, evaluation gate, tracing; tool loop, guardrails, prompt injection; LLM APIs, prompting, RAG, ReAct; training–serving skew, containers, CI/CD, deployment strategies; local and sovereign model serving; engineering with AI coding agents; MCP, multi-domain agents, agent evaluation; team delivery to a client brief.
- **Project:** AppealGraph. For a rejected health-insurance claim, predict how India's Insurance Ombudsman would rule, explain it with the clauses and similar past awards, estimate rupee exposure, and recommend settle / stand firm / escalate. GraphRAG + tool-using agents on top of classical models.

## Hard constraints from the team

1. **Real data only. No synthetic data**, ever, for training or evaluation. (Prompt-injection test strings in Phase 7 are test fixtures, not data; agree this with the instructor.)
2. No MIMIC, no CMS. Indian data.
3. **Ombudsman data only** for the labelled cases. No paid APIs (Indian Kanoon API was ruled out for cost).
4. Build step by step; each phase ends with an exit check.

## How we got here (so nobody re-explores dead ends)

- Original idea (from a capstone list): GraphRAG revenue-integrity copilot mapping clinical notes to codes. Dropped: no open Indian clinical notes with codes exist.
- Pivot: claim *denials* instead of coding. First plan used recent monthly Ombudsman awards (2019+) and the May 2024 IRDAI Master Circular for drift.
- Finding: the CIO awards archive page (`cioins.co.in/AwardsHArchive`) now redirects to the homepage, and the CIO annual report 2023-24 says recent awards are downloadable only by the complainant via OTP. So **nothing after 2017 is public**.
- The **old synopsis books** still exist at their original URLs (`cioins.co.in/GIC/mediclaim/Mediclaim-Book{n}.pdf`, `GIC/groupmediclaim/GroupMediclaim-Book{n}.pdf`, `GIC/overseasmediclaim/OverseasMediclaim-Book{n}.pdf`, plus `Individual Mediclaim -Gen{n}.pdf`). `scripts/probe_books.py` finds them; 47 found.
- Consumer-court judgments (Indian Kanoon, GrahakNyay) were considered as an alternative and rejected by the team (cost / Ombudsman-only).

## The dataset (v1, built 1 Dec 2026)

- 4,829 awards, 4,764 health-related, from 44 PDFs (3 scanned books skipped). See `docs/datasheet.md`.
- 12 offices; Ahmedabad largest (1,443). Years 2004–2014 continuous, 2015 missing, 160 awards in 2016–17.
- Fill: case ref 97%, insurer 99.9%, award date 93%; claimed amount only 26%, awarded amount 17%.
- `outcome_guess` and `reason_guess` are **keyword heuristics, not audited labels**. Unknown: 1,026 outcomes, 1,129 reasons.
- 363 rows have no clean facts/decision split; exclude from training.
- Parser is `scripts/parse_synopses.py` (v3.1). It handles five header layouts, redacts complainant names, and has a leakage guard that keeps verdict phrases out of `pre_decision_text`. v3.1 (2 Dec) keys Kochi awards on complaint number; **re-run it to produce dataset v2**.

## Key design decisions

- **Client:** an insurer's grievance cell or a TPA claims-quality team ("which of our rejections would the ombudsman overturn, and why?"), *not* a hospital desk. Secondary use: a policyholder-advocacy desk. Positioned as decision support plus method, not advice on today's rules.
- **Splits by award year:** train 2004–2010 (~2,980; grouped 5-fold CV by office), validation 2011–2012 (~660), test 2013–2014 (~805), shifted test 2016–2017 (~160).
- **Drift study:** 2013–14 vs 2016–17. Confound to state: that boundary mixes IRDAI's 2016 health regulations with the 2017 Ombudsman Rules (award format changed). Verify regulation dates before writing them up.
- **Key analysis (Phase 3):** the facts in each synopsis are the ombudsman's own post-decision summary, so framing may leak the outcome. Train a **conservative model on structured fields only** (insurer, office, year, policy type, reason class) and a full-text model; report the gap. Headline the conservative numbers for any real-world claim.
- **Rules layer (Phase 4):** period-correct. Awards cite old standard Mediclaim clauses (4.1 pre-existing disease, 4.2/4.3 waiting periods, 4.8/4.10 hospitalisation for diagnosis only, 5.3/5.4 late intimation and late claim submission). Build the clause table from wording quoted inside the awards, plus the IRDA regulations of 2004–2017. Rules carry effective dates.
- **Finance (Phase 6):** E = p × D × r − c. Inflation-adjust 2004–2017 rupees with official CPI (MOSPI/RBI) before any comparison. Use CGHS 2025 / PM-JAY HBP 2022 rates only as labelled estimates where amounts are missing.
- **Scope cuts if time runs short, in order:** three agents → one agent with tools; four retrieval methods → hybrid vs GraphRAG; shadow/canary → written runbook. **Never cut Phases 2–3.**

## Phase status

| # | Phase | Status |
|---|---|---|
| 0 | Setup (repo, CI, rules, DVC) | Done; DVC store is a private Google Drive folder |
| 1 | Data acquisition and parsing | Done (parser v3.2) |
| 2 | Labels and leakage audit | Done (PR #1 merged): dataset v2 (`data/awards_v4.csv`), `docs/datasheet.md`, `docs/labelling_guide.md` |
| 3 | Classical baselines + conservative-model comparison | Done: see `docs/model_card.md` and `docs/test_runs.md` (PR #2) |
| 4 | Knowledge graph and retrieval | Done (PR #4 merged): `docs/search_card.md`, `docs/rules_sources.md` |
| 5 | Agents and MCP tools | Done (PR #5): one assistant with tools, `docs/assistant_card.md`; money tool waits for Phase 6 |
| 6 | Finance layer (Harsha) | Done: amounts (PR #3 merged, `docs/finance_amounts.md`) and the assistant's money tool (`src/appealgraph/money.py`, `docs/assistant_card.md`) |
| 7 | Productionise (Docker Compose, CI eval gate, tracing, local LLM, injection suite) | Done (branch phase7-production): `docs/operations_card.md`, `docs/release_guide.md` |
| 8 | Drift study and handover | Built, waiting for checks: `docs/final_report.md`, `docs/drift_study.md`, `scripts/demo.py`, slides |

## Decisions made during Phase 2 (3–5 Dec 2026)

- **Labels:** hand labels for 255 awards (shared 30 settled together, plus own sheets); local-AI labels (qwen3.5:9b via Ollama) for 728 training awards the parser could not read, checked blind on 50 (outcome 90%). Everything else keeps the parser guess. `outcome_source` / `reason_source` record which.
- **Quality:** people agree on outcome (kappa 0.89); win-vs-loss labels about 91% right. Reasons are rough (kappa 0.48; about 65–75% right).
- **Leakage:** the ruling still leaks into `pre_decision_text` in about 30% of awards, including about 1 in 4 heading-split awards. So the **headline model uses structured fields only**. Text models use only `text_ok` awards (a person marked the split Y and the facts have no ruling words): 25 for now. Awards with a guessed year are left out of validation and test scoring.
- **Amounts (for Phase 6):** `claimed_amount_guess` and `awarded_amount_guess` are parser guesses, not yet checked. Lakh/crore wording and multiple amounts per award need work before use.
- **Data storage:** DVC, store in a private Google Drive folder; each person sets the path in their local DVC config. The PDFs are **not** in DVC: the Google Drive app renamed DVC's PDF files (added `.pdf`), which broke `dvc pull`. They are a plain folder, `AppealGraph-private/raw_pdfs/`. Don't put binary files into DVC through the Drive app.

## Phase 2 in detail (original plan)

1. **Hand audit (humans):** 100 rows in `data/audit_sample.csv`; add columns `outcome_true`, `reason_true`, `split_ok` (Y/N), `notes`. Both people label the same 30 rows, then 35 each.
2. **`scripts/audit_report.py` (agent can write):** Cohen's kappa on the shared 30; accuracy of `outcome_guess` / `reason_guess` vs hand labels with Wilson 95% intervals; confusion matrices; share of `split_ok = N`.
3. **`scripts/label_with_local_llm.py` (agent can write):** label unknown outcomes and reasons with a local model through Ollama (no hosted APIs; award text has real names). Fixed prompt, the taxonomy below, JSON output, temperature 0. Validate against the hand labels before trusting it.
4. **`scripts/leakage_checks.py` (agent can write):** verdict-phrase scan of model inputs (expect 0); formatting-only probe (length, line count) must score at chance; MinHash near-duplicate check across splits; no feature dated after the award.
5. Freeze **dataset v2** with final labels.
**Exit check:** kappa ≥ 0.7; outcome-label accuracy ≥ 90% on the audit; leakage probe at chance.

## Taxonomies

- **Outcome:** ALLOWED, PARTLY_ALLOWED, DISMISSED, REMANDED, CLOSED_NO_AWARD, NON_ENTERTAINABLE. Binary target for Task 2: favourable = ALLOWED or PARTLY_ALLOWED; drop REMANDED / CLOSED_NO_AWARD / NON_ENTERTAINABLE from outcome training.
- **Reason:** PED (pre-existing disease), WAIT (waiting period), HOSP (hospitalisation not needed / diagnostic only), DOCS (late intimation, late submission, missing documents), RNC (reasonable and customary / excess charges), ROOM (room-rent proportionate deduction), NONPAY (non-payable items), MISREP (non-disclosure, misrepresentation, fraud), EXCL (specific exclusion), COVERAGE (not covered, policy cancelled or broken), OTHER.

## Plan documents (human reference; these are claude.ai pages an agent cannot open)

- Build plan (current): https://claude.ai/artifact/LeptEFTRUHjX6MzPtX8QdE
- Original outline with architecture diagrams (client section outdated: says hospital desk): https://claude.ai/artifact/2yR1c9vdkdU3srmMJUvY6y
