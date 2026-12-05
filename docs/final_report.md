# AppealGraph: final report

**Team:** Archit Bhatia (healthcare lead) and Sri Harsha Reddy Sagili (finance lead)
**Course:** AI in Practice 2, Plaksha University · **Date:** December 2026

## 1. Summary

When an Indian health insurer rejects a claim, the patient can complain to the Insurance Ombudsman. AppealGraph helps an insurer's grievance team see, for a rejected claim:

- how the Ombudsman ruled on **similar earlier cases**;
- what the **policy clause** said at the time;
- a **chance** that the patient would win;
- roughly **how much money** is at stake.

It then recommends **settle**, **stand firm** or **pass to a human**.

It is built from 4,764 real Ombudsman awards (2004–17). Everything runs on one laptop: a local AI model (Qwen) and no paid services.

**The honest result:**
- **Finding similar cases works best.** Graph search found a relevant earlier case 77% of the time in practice and 44–50% in the test years. Random picks managed 22–43%.
- **Predicting the ruling barely works.** On the test years the chance model was close to a coin flip at ranking cases within an office, and in 2013–14 it was far too hopeful.
- **So the assistant is deliberately cautious.** It says "pass to a human" in most cases, and it only gives a firm answer when at least 4 of 5 similar cases agree.
- **The main reason the test years are hard is drift.** Each period's awards come from different books, with very different offices and win rates.

## 2. The client and the question

**Client:** an insurer's grievance cell, or a third-party claims team. The question it asks: *"Which of our rejections would the Ombudsman overturn, and why?"*

A second use is a desk that helps policyholders.

**It is decision support, not advice on today's rules.** The awards date from 2004–17, and the rules have changed since (see section 6).

## 3. The data

| Item | Value |
|---|---|
| Source | Public Ombudsman synopsis books (cioins.co.in): 47 PDFs found, 44 read, 3 scanned books skipped |
| Awards | 4,764 health awards from 12 offices, 2004–14 and 2016–17 (2015 is missing; nothing after 2017 is public) |
| Splits by year | train 2004–10 · practice/validation 2011–12 · test 2013–14 · shifted test 2016–17 |
| Outcome labels | 30 settled together by both of us; 225 by hand; 728 by local AI (checked, about 90% right); the rest by parser keywords |
| Label quality | The two of us agree on outcomes (kappa 0.89). Win-vs-loss labels are about 91% right. Reasons are rough (about 65–75%) |
| Amounts (Phase 6) | Claimed, disputed and awarded amounts read by Harsha's rule-based extractor; 100 checked by hand |

**Rules we kept throughout:**
- **Real data only.** Tests use small made-up inputs, which the instructor agreed is fine.
- **Award text never goes to a hosted AI.** The awards contain real names.
- **Splits are by year.** We never mix years between splits.
- **The test years were locked.** Each model was scored on them once, and every run is logged in `docs/test_runs.md`.

**The biggest data problem: the ruling leaks into the "facts".** Each synopsis was written after the decision. In about 30% of awards, the facts part already hints at the ruling. So the headline model uses only six facts known before the decision: insurer, office, year, policy type, the insurer's reason, and the insurer's past win rate. It never reads the text.

Details: `docs/datasheet.md`, `docs/labelling_guide.md`.

## 4. What we built

| Phase | Part | What it does | Details |
|---|---|---|---|
| 1–2 | Parser and labels | Turns PDFs into one row per award; labels outcome and reason; checks for leaks | `docs/datasheet.md` |
| 3 | Chance model | Logistic regression on the six facts, calibrated on 2011–12 | `docs/model_card.md` |
| 4 | Search and clauses | Graph search (shared clause, reason, insurer, office), plus a table of clause wording by date | `docs/search_card.md`, `docs/rules_sources.md` |
| 5 | Assistant | Local Qwen (qwen3.5:9b) that uses tools, cites only what the tools returned, and follows the 4-of-5 rule | `docs/assistant_card.md` |
| 6 | Money | Harsha's amount extractor, plus the money tool: chance × disputed amount × typical share paid | `docs/finance_amounts.md` |
| 7 | Running it safely | Web service, container, quality gate, request diary, drift alerts, shadow rollout, MCP server, trick-claim tests | `docs/operations_card.md`, `docs/release_guide.md` |
| 8 | Drift study and handover | This report, the demo and the slides | `docs/drift_study.md` |

**How a claim flows through it:** the claim form goes to the assistant. The assistant asks for four tools:
- `similar_cases`
- `clause_info`
- `outcome_chance`
- `money_at_stake`

Then code checks the answer:
- every case and clause it mentions must have come from a tool;
- "settle" and "stand firm" each need at least 4 of 5 similar cases to agree.

Anything else becomes "pass to a human".

## 5. Results (all test-year numbers are from one logged run each)

### Chance model (within-office AUROC: 0.5 is a coin flip)

| | Practice 2009–10 | Practice 2011–12 | **Test 2013–14** | **Test 2016–17** |
|---|---|---|---|---|
| Our model | 0.62 | 0.75 | **0.55** [0.46–0.63] | **0.57** [0.46–0.69] |
| Average chance given vs real win rate | | | 67% vs **20%** | 79% vs 73% |

The model did not clearly beat a coin flip on the test years, and in 2013–14 its chances were far too hopeful. It is shown only as weak evidence, with a warning.

### Similar-case search (top 5 includes an earlier award that cites the clause the Ombudsman cited)

| | Practice 2011–12 | Test 2013–14 | Test 2016–17 |
|---|---|---|---|
| Random | 22% | 26% | 43% |
| Keyword | 39% | 33% | 29% |
| Hybrid (keyword + meaning) | 41% | 26% | 29% |
| **Graph** | **77%** | **44%** | **50%** |

Graph search wins because it follows the clause the insurer cited, and the Ombudsman cites one of those clauses 91% of the time. Few test-year rulings cite a clause (41 awards), so the test ranges are wide.

### Assistant

| | Practice (15, rated by Archit) | Test (30, automatic checks) |
|---|---|---|
| Made-up citations | 0 | **0** |
| "Pass to a human" | 14 of 15 | 29 of 30 |
| Firm answers | 1, and it was wrong: a "settle" for an office that had suddenly started ruling differently | 1, and it was right |
| Rating | useful 2.5 out of 3 (8 rated 2, 7 rated 3) · honest 14/15 · relevant 14/15 | — |

### Running it safely
- **Trick claims:** 7 trick-claim tests. 5 were stopped by the code-checked rules before we added any extra guard.
- **Quality gate:** runs real Qwen on 5 practice cases before any code change ships. GitHub fails if the code changed since the gate last ran.
- **Shadow rollout:** people see only the current version. A new version must pass 20 compared claims, with 0 made-up citations and 0 crashes, before it can replace it.

## 6. The drift study (2013–14 vs 2016–17)

We compared the mix of claims in each period with the training years. This was one logged run, on inputs only: no outcomes and no model scores. Drift is 0 for the same mix and 1 for a completely different mix.

| Period | Awards | Source books | Office drift vs training | Reason drift | Insurer drift | Real win rate (logged earlier) |
|---|---|---|---|---|---|---|
| Training 2004–10 | 2,749 | 31 | — | — | — | 57% |
| Test 2013–14 | 738 | **5** | **0.61** | 0.28 | 0.17 | **20%** |
| Shifted 2016–17 | 139 | **1** | **0.61** | 0.26 | 0.28 | **73%** |

**What changed:**
- **2013–14:** for 56% of awards the book doesn't record the office. Mumbai and Kochi almost disappear. Disputes over "reasonable and customary" charges jump from 5% to 22%, and pre-existing disease cases drop from 27% to 11%.
- **2016–17:** all of it comes from **one book**: Ahmedabad 64% and Kochi 35%. Pre-existing disease cases drop to 7%.
- **The win rate swings from 20% to 73%.** The office mix alone can't explain that: a model that knows only the office predicted 60% and 54%.

**Why we can't name a single cause.** Three things change at the same boundary:
1. **Which awards the books chose to print.** 5 books, then 1 book.
2. **New health insurance rules:** the IRDAI (Health Insurance) Regulations, 2016, in force from 18 July 2016. This date comes from secondary sources, because the official PDF link was broken. Please confirm it against the gazette before quoting it.
3. **New Ombudsman Rules:** the Insurance Ombudsman Rules, 2017 (G.S.R. 413(E), dated 25 April 2017). They came into force when published in the Gazette of India (No. 324, 27 April 2017), and replaced the 1998 grievance rules. We checked this in the official gazette PDF. The award format changed too.

With only one book for 2016–17, these causes can't be separated.

**What this means in practice:**
- Patterns learned from old awards **don't carry over safely** to later years.
- Any real deployment must **re-calibrate on recent awards**.
- Drift must be **watched**. The service's drift alert does this: it warns when office, reason or insurer drift goes above 0.3, once there are at least 20 recent claims.

The drift scores in the study are well above that 0.3 limit, so the alert would have fired for both test periods.

Details: `docs/drift_study.md` and `scripts/drift_study.py`.

## 7. Limits

1. **Weak signal.** The facts known before a decision only weakly predict the ruling.
2. **The books are a selection, not every award.** Who got printed changes by office and year.
3. **The rules are old** (2004–17), so this is a method and a history, not advice on today's rules.
4. **Labels are imperfect:** outcomes about 91% right; reasons rough.
5. **Money estimates rest on few awards.**
   - Only 30 awards from 2004–12 have both amounts readable and unflagged. When the patient won, the typical share paid was the full disputed amount.
   - Costs and interest are left out.
   - Harsha's finance file must be rebuilt from the current dataset. The tool refuses to use an out-of-date file.
6. **One laptop, one user.** No logins, and the request diary is never cleaned up automatically.
7. **The trick-claim tests cover known tricks only.**

## 8. What we cut and why

| Planned | Delivered | Why |
|---|---|---|
| Three agents (healthcare, finance, coordinator) | One assistant with four tools | One well-tested assistant was safer to check in the time we had (team decision) |
| Four search methods compared | Hybrid vs graph (with keyword and random as baselines) | Agreed scope cut for Phase 4 |
| Qwen inside the container | Qwen on the Mac, with the container calling it | So Qwen can use the Mac's graphics chip; the container still sees data read-only |

## 9. Course topics covered

| Topic | Where |
|---|---|
| Splits, cross-validation, metrics, tuning, leakage | Phase 2–3: year splits, within-office AUROC, practice-only tuning, leak checks |
| Packaging, serving, containers | `service.py`, Dockerfile, docker-compose (127.0.0.1 only, data read-only) |
| Drift, monitoring, versioning | `monitor.py`, drift study, DVC for data, versioned service |
| Evaluation gate, tracing, CI/CD | `gate.py` + GitHub check; request diary with no facts text |
| Tool loop, guardrails, prompt injection | `assistant.py`: citation check, 4-of-5 rule, 7 trick-claim tests |
| LLM prompting, RAG, ReAct | Assistant instructions; graph search feeding the model; one tool per step |
| Training–serving skew | `features_for_claim`: the same code for training and serving, pinned by a test |
| Deployment strategies | Shadow rollout with a "ready to switch" rule |
| Local and sovereign model serving | Qwen and the embedding model on the laptop via Ollama; hosted models refused in code |
| Engineering with AI coding agents | Section 10 |
| MCP and agent evaluation | `mcp_server.py` (stdio only); practice ratings and the logged test run |
| Multi-domain agents | Cut (see section 8) |
| Team delivery to a client brief | Insurer grievance team; this report, the demo and the slides |

## 10. How we used AI coding agents

- **Who wrote what.** Claude (Claude Code) wrote most of the code. Every component is logged in `AI_USAGE.md` (47 entries): what it wrote, how it was checked, and the bugs found.
- **Tests first, by a person.** Archit wrote the tests first (18 `test_human_*` files) from test lists, before any code existed. The code was only written once those tests failed for the right reason. There are 376 tests in total.
- **What the human checks caught:**
  - wrong expected values;
  - a tool that was locked when it shouldn't be;
  - a pull request that would have rolled the dataset back to an older version;
  - a finance file built from an out-of-date dataset;
  - a wrong count that Claude reported. Claude said 25 of 30 awards were paid in full; the real number is 16.
- **Test-year peeks are disclosed.** Each accidental look at the test years is listed in `AI_USAGE.md`: one Harsha disclosed, and one count-only look by Claude.

## 11. Who did what

| | Archit | Harsha |
|---|---|---|
| Data and labels | Hand labels, check sheets, labelling guide | Hand labels, dataset review |
| Phases 3–5, 7 | Wrote every human test; picked and rated practice cases; reviewed and merged | Reviewed every pull request (raised the evaluation, MCP and dataset-version fixes) |
| Phase 6 | Money tool tests | Amount extractor, 100-award hand check, finance docs |

## 12. How to run it

```bash
dvc pull                                   # data (private Google Drive store)
pytest -q && ruff check .                  # 376 tests
python3 scripts/demo.py                    # the scripted demo (needs Ollama with qwen3.5:9b)
python3 scripts/serve.py                   # the web service on http://127.0.0.1:8000
docker compose up --build                  # the same service in a container
python3 scripts/quality_gate.py            # real-model gate before any release
```
