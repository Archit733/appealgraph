# Amount extraction audit (counts only)

Extractor `amounts-1.1` on `data/awards_v4.csv` (md5 `4168b5b95f0c8a62d7c21c886ccf120c`), 4764 awards.
No award text is in this report. Evidence and candidate values live in the local CSV.

## Amount status by group

| group | awards | complete | partial | ambiguous | missing | review required |
|---|---|---|---|---|---|---|
| train | 2977 | 120 | 1663 | 128 | 1066 | 1520 |
| val | 661 | 105 | 400 | 47 | 109 | 408 |
| test | 805 | 227 | 495 | 41 | 42 | 261 |
| shifted | 160 | 15 | 84 | 13 | 48 | 127 |
| none | 161 | 11 | 87 | 7 | 56 | 101 |

## Fields filled (any group)

| field | filled | share |
|---|---|---|
| claimed_inr | 1618 | 34.0% |
| already_paid_inr | 623 | 13.1% |
| disputed_inr | 799 | 16.8% |
| awarded_inr | 705 | 14.8% |
| insurer_offered_inr | 41 | 0.9% |
| ex_gratia_inr | 112 | 2.4% |
| settlement_inr | 76 | 1.6% |

## Where awarded amounts come from

| source | awards |
|---|---|
| (none) | 2210 |
| dismissed_no_directive | 1849 |
| directive | 705 |

## Review reasons (an award can have several)

| reason | awards |
|---|---|
| allowed_without_amount | 1543 |
| multiple_complaint_refs | 745 |
| interest_directed_not_extracted | 261 |
| claimed_ambiguous | 132 |
| ruling_covers_other_complaints | 124 |
| paid_ambiguous | 110 |
| other_complaint_refs_in_ruling | 108 |
| competing_amounts_in_ruling | 103 |
| disputed_ambiguous | 78 |
| percentage_award_only | 76 |
| awarded_ambiguous | 53 |
| awarded_vs_claim_minus_paid | 47 |
| disputed_vs_claim_minus_paid | 44 |
| disputed_stated_ambiguous | 26 |
| awarded_exceeds_disputed | 17 |
| ex_gratia_unlinked_to_complaint | 15 |

## Known limits

- Awarded amounts are found for only part of the allowed or partly allowed awards. Most of the rest have no directive amount the rules can read (`allowed_without_amount`). They stay missing, never zero.
- The rules pick out ruling wording such as 'directed to pay', 'payment of', 'made payment of'. Wording outside those phrases is not read.
- A claimed or paid amount with two different values in the facts is left ambiguous, not chosen.
- Recovery ratios above 1 and ruling amounts that exceed the disputed amount are flagged, not clipped.
- Precision was not measured for this v1.1 snapshot. A separate 100-record manual review was completed later; see `reports/finance/amount_audit_v1.2.md` for its results and limitations.
- Rule development involved six manually investigated awards and class-level counts across dataset groups. One manually investigated award came from the 2013 test period. This represents prior exposure to test-period information during development. The test period is therefore not claimed to have been completely untouched.
- The 100-record manual review sample is drawn only from the training and validation groups. Test-group awards are not included in that sample.
