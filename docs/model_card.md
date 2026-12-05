# Model card: Ombudsman outcome model (Phase 3)

## In one line

Given a rejected health-insurance claim, the model gives a chance that the patient wins at the Insurance Ombudsman, using only six facts known before the decision. On the locked test years it did **not** clearly beat a coin flip at ranking cases inside an office, and its chances were far too hopeful in 2013–14. Treat it as weak evidence, never as a decision.

## What it is

| Item | Value |
|---|---|
| Model | Logistic regression, C = 0.3, then a calibrator (Platt scaling) |
| Inputs (approved list only) | insurer, office, year, policy type (individual / group / overseas), the insurer's rejection reason, the insurer's past win rate (earlier awards only) |
| Never used | the award text, the Ombudsman's reasoning, outcomes, awarded or claimed amounts |
| Output | chance the patient wins (allowed or partly allowed) |
| Trained on | 2004–10 awards with a win or loss (2,749) |
| Calibrated on | 2011–12 (520 awards) |
| Code | `src/appealgraph/features.py`, `src/appealgraph/evaluate.py`, `scripts/final_test_run.py` |
| Tests | `tests/test_human_phase3.py` (36 tests, written by Archit before the code) |

## How it was chosen and tested

- **Practice exams only for every choice.** Exam 1: train 2004–08, score 2009–10. Exam 2: train 2004–10, score 2011–12.
- **Main score: within-office AUROC.** That is, how often a winner is ranked above a loser *inside the same office*, averaged over offices. 0.5 is a coin flip.
  - **Why:** the award books are lopsided by office in some years. In 2010–12 the Delhi and Kolkata books are almost all wins, and Ahmedabad 2012 is mostly losses. Plain AUROC then mostly measures which office an award came from.
- **Tuning:** 12 settings, chosen on exam 1 only.
- **Final test:** run **once** on 2013–14 and 2016–17, and logged in `docs/test_runs.md`.
- **Left out of scoring:** awards whose year was only guessed (162).

## Results

**Within-office AUROC, with 95% ranges**

| | Exam 1 (2009–10) | Exam 2 (2011–12) | **Test 2013–14** | **Test 2016–17** |
|---|---|---|---|---|
| Office only | 0.50 | 0.50 | 0.50 | 0.50 |
| **This model** | 0.62 [0.56, 0.66] | 0.75 [0.60, 0.82] | **0.55 [0.46, 0.63]** | **0.57 [0.46, 0.69]** |

**Are its chances honest?**

| | Average chance given | Real win rate | Brier (lower is better) |
|---|---|---|---|
| Test 2013–14 (738) | 67% | **20%** | 0.364 (office only: 0.287) |
| Test 2016–17 (139) | 79% | 73% | 0.200 (office only: 0.221) |

## Checks that passed (practice years)

- **The 728 AI-labelled training cases:** leaving them out changes the score by less than 0.01.
- **Reasons chosen by people who saw the ruling:** replacing them with reasons read from the facts only changes the score by less than 0.01.
- **Leaky text model:** a model reading the Ombudsman's facts summary (where the ruling sometimes leaks) did not clearly beat this model: +0.05 on 2009–10 and −0.06 on 2011–12, with overlapping ranges. It is a warning sign only, never a result (`scripts/leaky_text_upper_bound.py`).

## Limits

1. **Weak signal.** Facts known before the decision only weakly predict the ruling, and the signal faded on the test years.
2. **The books are a selection.** Which awards were printed changes by office and year, so win rates learned from them shift. A calibrator fitted on older years cannot fix a later shift.
3. **Old rules.** The awards are from 2004–17. Regulations and the Ombudsman Rules have changed since.
4. **Labels.** Win-or-lose labels are about 91% right (parser and local AI); reasons are rough.
5. **Only disputes that reached the Ombudsman.** Claims settled earlier are not in the data.
6. **The 95% ranges are probably too narrow.** They resample single awards, but awards from the same office are related (same Ombudsman, same book). An office-grouped ("cluster") bootstrap would give wider ranges, but with only 5–8 offices per exam it would be unstable. We did not recompute the test results with a new method after seeing them, to keep the test-once rule. Wider ranges would not change the conclusion, because the test ranges already include 0.5. From Phase 4 on, the range method is chosen before looking at results. (Raised in Harsha's review.)

## How to use it (and how not to)

- **Do** show the chance as weak, supporting evidence, next to the relevant clauses and similar past awards (Phases 4–5).
- **Do** show a range, not one number, and say which period it was calibrated on.
- **Don't** use it alone to decide whether to settle, stand firm or escalate.
- **Don't** feed a single chance into the money formula (Phase 6) as if exact. Use a range and say how uncertain it is.
- **Don't** compare its chances across periods without re-calibrating on the most recent awards available.

## What would improve it

- More recent awards, if ever published, to re-calibrate on.
- Facts not in the synopses (claim amount at rejection, hospital, diagnosis code), recorded **before** the decision.
- Per-office calibration, if each office has enough recent awards.
