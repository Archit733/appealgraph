# Labelling guide

How to label an Ombudsman award by hand. Use this for every new label sheet, so two people labelling the same award reach the same answer.

Rules marked **(agreed)** were decided by Archit and Harsha. Rules marked **(proposed)** are suggestions; confirm or change them before the next labelling round.

## Before you start

- **Work blind.** Don't look at the parser's guesses or the AI's labels while labelling.
- **Keep it private.** Award text has real names. Never paste it into an online AI tool, chat, issue or screenshot.
- **Use the exact codes below, in capitals.** No other words in the code columns. Explanations go in `notes`.
- **If you can't decide,** leave the code blank and say why in `notes`. A blank is better than a guess.

## Columns you fill

| Column | What to put |
|---|---|
| `outcome_true` | Who won: one outcome code |
| `reason_true` | Why the insurer rejected or cut the claim: one reason code |
| `split_ok` | Y or N: does the facts part keep the ruling hidden? |
| `notes` | Anything unclear, a second reason, or why you chose a code |

## 1. Outcome: what did the Ombudsman decide?

| Code | Use when |
|---|---|
| `ALLOWED` | The insurer must pay the whole disputed claim, or the rejection is set aside in full |
| `PARTLY_ALLOWED` | The insurer must pay part of the claim, less than what the patient asked for |
| `DISMISSED` | The insurer's decision stands. Nothing more to pay |
| `REMANDED` | Sent back to the insurer to look at again, with no amount decided |
| `CLOSED_NO_AWARD` | No ruling on the merits: settled, withdrawn, or agreed between the two sides. **(agreed)** "Settled outside court" and "settled during proceedings" go here |
| `NON_ENTERTAINABLE` | The Ombudsman couldn't hear it: for example too late, already in a court or consumer forum, or outside its powers |

**Spelling:** always `PARTLY_ALLOWED`, never "partially allowed".

**(proposed) Ex-gratia payments:** if the Ombudsman says the insurer was right but still orders a goodwill (ex-gratia) payment, use `PARTLY_ALLOWED` and write "ex-gratia" in `notes`.

## 2. Reason: why did the insurer reject or cut the claim?

Label the **insurer's** reason, not the Ombudsman's view of it.

| Code | Use when the insurer said… | Old Mediclaim clause |
|---|---|---|
| `PED` | The illness existed before the policy started, so it's excluded | 4.1 |
| `WAIT` | The claim fell inside a waiting period (first 30 days, or the 1–2 year wait for named illnesses) | 4.2, 4.3 |
| `HOSP` | Hospital stay wasn't needed: tests only, under 24 hours, or could have been treated as an outpatient | 4.8, 4.10 |
| `DOCS` | Late notice, late claim papers, or missing documents | 5.3, 5.4 |
| `RNC` | The item is covered, but the bill is higher than "reasonable and customary" | |
| `ROOM` | The room cost more than the policy limit, so the whole bill was cut in proportion | |
| `NONPAY` | The item itself isn't payable (for example consumables, attendant or registration charges) | |
| `MISREP` | Something was hidden or false on the proposal form, or fraud | |
| `EXCL` | A named exclusion other than PED or waiting periods (for example dental, cosmetic, maternity, spectacles, alcohol-related) | 4.x |
| `COVERAGE` | Not covered by this policy: policy not in force, lapsed or cancelled, break in renewal, person not insured, sum insured used up, or treatment type outside the cover | |
| `OTHER` | None of the above fits. Say what it was in `notes` |

### Rules for hard cases

- **(agreed) Hidden illness:** if the insurer says the patient **hid** a past illness, use `MISREP`, not `PED`. Use `PED` only when the insurer just says the illness is pre-existing and excluded.
- **(agreed) Two reasons:** pick the **main** reason the insurer gave. If it's unclear and something was hidden, use `MISREP`. Write the second reason in `notes`.
- **(agreed) Keep `COVERAGE`** as its own code.

### Pairs we disagreed on most

These pulled our reason agreement down (kappa 0.48). Check them carefully.

| Pair | How to tell them apart |
|---|---|
| `OTHER` vs `COVERAGE` | If the insurer says "this policy doesn't cover it" for any reason, it's `COVERAGE`. Use `OTHER` only when no code fits, such as a pure delay in paying |
| `RNC` vs `NONPAY` vs `OTHER` | Item covered but charged too much: `RNC`. Item not payable at all: `NONPAY`. Use `OTHER` only if neither is true |
| `COVERAGE` vs `HOSP` | "You didn't need to be in hospital": `HOSP`. "This treatment, person or period isn't covered": `COVERAGE` |

## 3. Split check (`split_ok`): does the facts part hide the ruling?

Read **only the facts part** (`pre_decision_text`). Ask yourself: "Could I tell who won from this alone?"

- **Y:** the facts only describe the claim, the rejection and each side's arguments. You can't tell who won.
- **N:** the facts give the answer away. For example:
  - the Ombudsman's opinion appears ("the forum observed", "it is held");
  - a verdict word appears ("repudiation not justified", "insurer directed to pay", "complaint dismissed");
  - the wording clearly leans one way.

**(proposed) If unsure, mark N.** A wrong N only loses one award from the text models. A wrong Y lets a leak in.

Our agreement here was low (kappa 0.47), and Harsha marked N more often than Archit. When in doubt, follow the stricter reading.

## 4. After labelling

1. Save the sheet with the same columns, and put it in the shared private Google Drive folder.
2. The sheet gets checked by `scripts/build_dataset_v2.py`. It stops if a code is misspelt, a label matches no award, or two people disagree with no final answer.
3. **When two people label the same awards,** they settle disagreements together in a "settle" sheet. That sheet becomes the final answer.

## How well this worked so far (Phase 2, 30 shared awards)

| Label | Agreement (kappa) | Target |
|---|---|---|
| Outcome | 0.89 | 0.7 ✓ |
| Reason | 0.48 | 0.7 ✗ |
| Split check | 0.47 | 0.7 ✗ |
