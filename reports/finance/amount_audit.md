# Amount extraction audit (counts only)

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
- Precision is not yet measured. Run the hand check in `data/finance/amount_review_sample.csv` before using these amounts for modelling.
- Rules were tuned on the six hand-investigated awards and on class-level counts across all groups. No hand labels were used for tuning. One of the six (A00131) is a 2013 test-group award. Test-group amounts have not been checked by hand.
