# Amount extraction audit (counts only)
> **Historical report — amounts-1.0 (superseded)**
>
> This report contains historical results from extractor version `amounts-1.0`. It is retained for audit history and must not be used as the current Finance Layer output.
>
> Version `amounts-1.0` incorrectly recorded some dismissed complaints without a monetary directive as `awarded_inr = 0`. Version `amounts-1.1` corrects this by representing these cases separately as `dismissed_no_directive`, with a blank awarded amount.
>
> The historical count of 716 directive amounts and 1,979 dismissed cases without a directive must be interpreted separately. The 1,979 cases are not monetary awards and must never be counted as zero-valued awards.

Extractor `amounts-1.0` on `data/awards_v4.csv` (md5 `4168b5b95f0c8a62d7c21c886ccf120c`), 4764 awards.
No award text is in this report. Evidence and candidate values live in the local CSV.

## Amount status by group

| group | awards | complete | partial | ambiguous | missing | review required |
|---|---|---|---|---|---|---|
| train | 2977 | 130 | 1683 | 128 | 1036 | 1389 |
| val | 661 | 107 | 407 | 47 | 100 | 258 |
| test | 805 | 227 | 502 | 41 | 35 | 189 |
| shifted | 160 | 19 | 99 | 13 | 29 | 98 |
| none | 161 | 13 | 90 | 7 | 51 | 80 |

## Fields filled (any group)

| field | filled | share |
|---|---|---|
| claimed_inr | 1620 | 34.0% |
| already_paid_inr | 623 | 13.1% |
| disputed_inr | 799 | 16.8% |
| awarded_inr | 2695 | 56.6% |
| insurer_offered_inr | 40 | 0.8% |
| ex_gratia_inr | 97 | 2.0% |
| settlement_inr | 76 | 1.6% |

## Where awarded amounts come from

| source | awards |
|---|---|
| (none) | 2069 |
| dismissed_no_directive | 1979 |
| directive | 716 |

## Review reasons (an award can have several)

| reason | awards |
|---|---|
| allowed_without_amount | 1497 |
| claimed_ambiguous | 132 |
| percentage_award_only | 131 |
| paid_ambiguous | 110 |
| competing_amounts_in_ruling | 105 |
| ruling_covers_other_complaints | 93 |
| disputed_ambiguous | 78 |
| other_complaint_refs_in_ruling | 74 |
| awarded_ambiguous | 53 |
| awarded_vs_claim_minus_paid | 47 |
| disputed_vs_claim_minus_paid | 44 |
| disputed_stated_ambiguous | 26 |
| awarded_exceeds_disputed | 17 |

## Known limits

- Awarded amounts are found for only part of the allowed or partly allowed awards. Most of the rest have no directive amount the rules can read (`allowed_without_amount`). They stay missing, never zero.
- The rules pick out ruling wording such as 'directed to pay', 'payment of', 'made payment of'. Wording outside those phrases is not read.
- A claimed or paid amount with two different values in the facts is left ambiguous, not chosen.
- Recovery ratios above 1 and ruling amounts that exceed the disputed amount are flagged, not clipped.
- Precision was not measured for this historical amounts-1.0 output. The later v1.2 manual review is documented in `reports/finance/amount_audit_v1.2.md`.
- Rule development involved six manually investigated awards and class-level counts across dataset groups. One manually investigated award came from the 2013 test period. This represents prior exposure to test-period information during development. The test period is therefore not claimed to have been completely untouched.
