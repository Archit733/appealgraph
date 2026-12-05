# Finance amount audit — manual review and corrections (v1.2)

## Scope

This report documents manual review and corrections applied after the
`amounts-1.1` deterministic extraction.

- Source dataset: `data/awards_v4.csv`
- Source dataset MD5: `4168b5b95f0c8a62d7c21c886ccf120c`
- Records: 4,764 awards
- Parser version: `amounts-1.1`
- Corrected working dataset: `data/finance/finance_amounts.csv`
- Original parser output: `data/finance/finance_amounts_v1.1.csv`

**Important:** v1.2 is a manually reviewed correction layer. It is not a
new parser version. The original v1.1 parser output is retained unchanged.

## Manual review sample

A 100-record sample was manually reviewed using the fields
`check_claimed_ok`, `check_awarded_ok`, `check_disputed_ok`, and
`check_notes`.

| Field | Correct (Y) | Incorrect (N) | Not assessable (NA) | Precision |
|---|---:|---:|---:|---:|
| Claimed amount | 22 | 3 | 75 | 88.00% |
| Awarded amount | 9 | 0 | 91 | 100.00% |
| Disputed amount | 8 | 2 | 90 | 80.00% |

Precision is calculated only over populated extractions that could be
assessed:

`precision = Y / (Y + N)`

NA means the extracted field was blank and could not be assessed for
precision. NA records are excluded from the denominator. These figures
measure value presence in the reviewed source, not recall or full semantic
field-classification accuracy.

In particular, a Y indicates that the extracted numeric value appeared
in the source. It does not necessarily establish that the amount was
assigned to the correct financial category. Category errors are documented
separately where identified.

The 100-record sample was drawn from the training and validation groups.
It does not include test-group awards.

## Confirmed field-level misses

Manual source inspection confirmed 12 missing field values in the original
v1.1 output. These values were added to the v1.2 working dataset.

### Claimed amounts

| Award ID | Confirmed claimed amount |
|---|---:|
| A00669 | ₹2,696 |
| A03686 | ₹1,85,350 |
| A03627 | ₹50,000 |
| A01840 | ₹2,06,788 |
| A03568 | ₹2,04,156 |
| A03778 | ₹3,09,443 |
| **Total** | **₹9,58,433** |

### Awarded amounts

| Award ID | Confirmed awarded amount |
|---|---:|
| A03476 | ₹1,52,433 |
| A03367 | ₹2,20,000 |
| A02860 | ₹1,31,770 |
| A01957 | ₹2,350 |
| **Total** | **₹5,06,553** |

### Disputed amounts

| Award ID | Confirmed disputed amount |
|---|---:|
| A01957 | ₹2,350 |
| A03265 | ₹4,760 |
| **Total** | **₹7,110** |

These are totals of the confirmed missing field values, not estimates of
the total financial exposure across the dataset. A01957 appears in both
the awarded and disputed lists because the same ₹2,350 is both explicitly
disputed and directed to be paid. Do not add the field totals together as
if they represented unique claims or unique awards.

## Classification corrections

Four records had an amount classified as disputed even though the source
supported it as the original claimed amount, not as a separately stated
disputed amount.

| Award ID | Correct claimed amount | Disputed amount after correction |
|---|---:|---|
| A03686 | ₹1,85,350 | Blank |
| A03627 | ₹50,000 | Blank |
| A03568 | ₹2,04,156 | Blank |
| A03778 | ₹3,09,443 | Blank |

For A03778, the separately identified insurer payment of ₹1,83,496 is
retained as `already_paid_inr`. The record does not establish a separate
exact disputed amount or quantitative Ombudsman award.

These four corrections are reclassifications, not four additional
confirmed field additions. They overlap with the claimed-amount additions
listed above.

## Provenance and metadata

For manually added values:

- `amount_source` records `human_review` for the relevant field.
- `field_status` records the field as `found`.
- `disputed_method` is `stated` for the two manually confirmed disputed
  amounts.
- `awarded_source` records `directive` where the source explicitly directs
  payment, and `dismissed_no_directive` where the source supports a
  no-award state.
- Existing valid parser evidence is retained.
- Stale disputed evidence was removed from the four reclassified records.
- Review warnings unrelated to the corrected amount are retained.

The original parser output remains available separately as v1.1.

## Validation

The v1.2 working dataset was compared with v1.1.

- Row count: 4,764 in both versions.
- Column count: 24 in both versions.
- Award IDs: unique in both versions.
- All 12 manually added field values were verified.
- All four claim/disputed reclassifications were verified.
- All 12 additions have `human_review` provenance.
- Key amount statuses, confidence values and review warnings were checked.
- The comparison identified 11 distinct records with changes.

The 11 changed records reflect overlap between the 12 field additions and
the four reclassifications. A01957 contributes two field additions but
only one distinct record.

## Limitations

- The review covers 100 records, not the full dataset.
- The sample is drawn from training and validation groups only.
- Precision does not measure recall or the number of missed amounts.
- Value-presence precision does not establish correct financial
  classification in every case.
- Manually confirmed misses are targeted corrections, not a random
  estimate of full-dataset error rates.
- Blank monetary values remain unknown or not extracted; they must never
  be interpreted as zero.
- Interest is not included in principal amounts.
- Multiple-complaint records require particular care because amounts may
  belong to different complaints.
- Manual corrections should be traceable to the source award and review
  record. Raw award-text evidence remains local-only.

## Related files

- Original parser audit: `reports/finance/amount_audit_v1.1.md`
- Manual review sample: `data/finance/amount_review_sample_v1.1.csv`
- Confirmed claimed misses: `data/finance/confirmed_claimed_misses_v1.1.csv`
- Confirmed awarded misses: `data/finance/confirmed_awarded_misses_v1.1.csv`
- Confirmed disputed misses: `data/finance/confirmed_disputed_misses_v1.1.csv`
- Corrected working dataset: `data/finance/finance_amounts.csv`
