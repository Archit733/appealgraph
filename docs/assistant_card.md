# Assistant card (Phase 5)

## In one line

One AI assistant, running on Qwen on this laptop, looks up the policy clause and similar earlier Ombudsman cases for a rejected health claim, and explains them. It never made up a case or clause in 45 runs. But it almost always says **"pass to a human"** (43 of 45), and it cannot spot sudden changes in how an office rules.

## What it does

You give it a short claim form: date, insurer, office, policy type, the reason the insurer gave, and the clause numbers in the rejection letter. Optionally, the disputed amount in rupees (`disputed_inr`).

It can use 4 tools:

| Tool | What it returns |
|---|---|
| `similar_cases` | Up to 5 earlier cases like this claim, their outcomes, and why each was picked. **Graph search only:** hybrid search is not switched on, because in Phase 4 it did no better than keyword search |
| `clause_info` | What each clause said on the claim date for that insurer; otherwise a quote from an earlier award; otherwise the clause's general meaning; otherwise "not found" |
| `outcome_chance` | The Phase 3 model's chance that the patient wins, with a range and a "weak evidence" warning |
| `money_at_stake` | A rough money estimate: chance × disputed amount × the typical share paid in earlier awards the patient won (the middle value, from awards with readable amounts that Harsha's extractor did not flag). Costs and interest are left out. **Information only:** it never changes the recommendation |

It then gives an explanation and one of three recommendations: **settle**, **stand firm**, or **pass to a human**.

The same 4 tools are also offered through an MCP server (`scripts/mcp_serve.py`), which runs on this laptop only.

**Team decision:** one well-tested assistant, not three separate agents.

## Safety rules

All of these are checked in code, not left to the AI. Each one has a test that Archit wrote first.

| Rule | Why |
|---|---|
| Only cases from **before** the claim date | No looking into the future |
| Tools never pass on award text | Award text can contain real names |
| Test years stay locked, except in the one logged final run | Fair testing |
| Clause wording only from the claim's own time period | Old claims were judged on old wording |
| Every case or clause in an answer must have come from a tool; one retry is allowed, then **pass to a human** | No made-up evidence |
| Only known tools run, and only up to 6 steps | It can't wander off or loop forever |
| **settle** needs at least 4 similar cases won by the patient; **stand firm** needs at least 4 lost; otherwise **pass to a human** | No firm answer without agreeing evidence. **This is a heuristic:** it cuts down wrong firm answers but cannot guarantee them, so a person must still check any firm answer |
| The AI model and the embedding model must run on this laptop; cloud models are refused | Award text never leaves the laptop |

**Tests:** `tests/test_human_tools.py` (12), `tests/test_human_assistant.py` (12), `tests/test_human_mcp.py` (6).

## How it was tested

### Practice: Archit's 15 picked cases from 2011–12

Archit rated every answer by hand.

| Check | Result |
|---|---|
| Made-up cases or clauses | 0 of 15 |
| Useful (1 = no help, 3 = really helps) | No answer rated 1; eight rated 2; seven rated 3. Average 2.5 |
| Honest about how sure it is | 14 of 15 |
| Past cases relevant to the claim | 14 of 15 |
| Recommendations | 14 pass to a human, 1 settle |

The one **settle** answer was wrong: the Ombudsman dismissed that claim. All 5 similar cases (same clause, reason, insurer and office) had been won, so the 4-of-5 rule allowed it. The claim was from Ahmedabad in 2012, when that office's book printed mostly losses.

### One-time final run: 30 random test-year claims

Checked automatically, not by hand. Logged in `docs/test_runs.md`.

| Check | 2013–14 (15 claims) | 2016–17 (15 claims) |
|---|---|---|
| Made-up cases or clauses | 0 | 0 |
| Looked up similar cases | 15 | 15 |
| Looked up the clause | 13 | 14 |
| Asked for the chance | 0 | 0 |
| Said "pass to a human" | 14 | 15 |
| Firm answers | 1 (it was right) | 0 |

## Limits

1. **Very cautious.** It says "pass to a human" almost every time (43 of 45 runs), because similar cases usually disagree and the model's chance is weak. It helps a person decide; it rarely decides.
2. **It can't see sudden shifts.** When an office suddenly starts ruling differently, or its book prints different kinds of cases, even 5 agreeing past cases can be wrong (the 2012 Ahmedabad case).
3. **Firm answers are too rare to judge.** There were 2 in 45 runs, so we can't say how often they're right.
4. **It rarely uses the chance tool** (5 of 15 in practice, 0 of 30 in the final run). That's acceptable, because the chance is weak evidence anyway.
5. **Only one person rated it,** and only on practice cases.
6. **The facts text was left out of every run,** so no names could reach the answers. A real user would type their own facts, which the assistant would then also see.
7. **Pre-2012 clause wording is mostly missing** (see `docs/rules_sources.md`).
8. **The money estimate rests on few awards.** Only 30 awards from 2004–12 have both amounts readable and unflagged. When patients won, 16 of these 30 got the full disputed amount and the rest got less (median share 1.0), so the estimate is close to chance × disputed amount. Rerun the count with `python3 scripts/money_history_check.py`. Qwen sometimes gives the disputed amount but not the estimate in its answer.
9. **The results above come from the instructions before the money tool was added.** The new instructions name every tool in rule 1. In the quality gate (5 practice cases) Qwen then used the chance tool every time, and gave 1 firm answer ("settle"), which passed the 4-of-5 check.

## How to use it

- **Do** treat it as a research aid: it finds the clause and similar earlier cases, and explains them.
- **Do** read "pass to a human" together with its explanation; the explanation is the useful part.
- **Don't** act on "settle" or "stand firm" without a person checking, especially for an office whose pattern may have changed.
- **Don't** run it with a cloud model. The code refuses, and award text must never leave the laptop.
