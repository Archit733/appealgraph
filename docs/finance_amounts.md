# Finance amounts: method, provenance and limits (Phase B)

Scope: `src/appealgraph/finance/amounts.py` (deterministic extractor `amounts-1.1`), built by
`scripts/extract_finance_amounts.py` into versioned finance outputs. The extractor joins to
`data/awards_v4.csv` on `text_sha1`. The shared awards dataset is not modified.

The original parser output is retained as `data/finance/finance_amounts_v1.1.csv`,
with its audit at `reports/finance/amount_audit_v1.1.md`.

A separate manually reviewed working dataset,
`data/finance/finance_amounts_v1.2.csv`, applies confirmed field-level additions
and classification corrections. **v1.2 is not a new parser version**: the
underlying deterministic parser remains `amounts-1.1`. Its review results and
limitations are documented in `reports/finance/amount_audit_v1.2.md`.
The finance CSVs and raw award-text evidence are local working files, not
automatically shared through Git.

## Method

1. **Find money.** Every `Rs`, `₹`, `INR`, `Rupees` amount, `/-` amount, and bare `N lakh` / `N crore` amount.
   Indian and Western comma grouping, decimals, lakh/crore. Values under ₹100 are dropped as typos.
2. **Split sentences** on full stops followed by a capital, and on line breaks. Abbreviations (Rs., Mr., No.) do not split.
3. **Find complaint references.** Two shapes are recognised:
   - the existing shape, e.g. `GI-476/2011-2012`, `G-63/11/20/12-13`, `GI/341/NIA/11`;
   - the dotted shape, e.g. `G 11.012.0145`: one letter prefix (1–4 capitals), 1–3 digits, `.`, exactly 3 digits, `.`, 3–5 digits.
     Dates such as `13.5.2004` and `28.09.2007` never match.

   An amount belongs to another complaint when the nearest complaint number before it (in the same sentence) is not
   this award's own. Such amounts are counted, never used. If the record cites **two or more distinct complaint numbers
   anywhere** (facts or ruling), the record is flagged `multiple_complaint_refs`.
4. **Classify each amount** from the words in its own comma-clause:
   - In the ruling, directive wording ("directed to pay", "payment of", "made payment of") wins.
   - Otherwise the nearest keyword decides: award, offer, ex-gratia, settled (= paid in the facts), disallowed/balance,
     then weaker claim, bill and assessed words.
   - **Ex-gratia** is recognised as `ex-gratia`, `ex gratia`, `ex- gratia`, `ex -gratia`, `ex  gratia` and similar
     spacing (`\bex\s*-?\s*gratia`), plus the older phrases (goodwill, as a gesture, out of compassion, humanitarian).
   - Limit and premium wording ("sum insured", "per day", "policy for") is ignored.
   - Releasing a sum the insurer already offered is an offer, not an award.
5. **Multi-complaint rulings.** When the ruling cites a complaint number other than this award's own, only sentences that
   cite this complaint can give directive or percentage amounts. With no own number known (`case_ref` blank) and two
   numbers in the record, the same rule applies: there is no boundary. An ex-gratia amount from an uncited sentence is
   kept as a candidate and flagged `ex_gratia_unlinked_to_complaint`.
6. **Resolve one value per type.** One distinct value: found. Several: ambiguous, with candidates kept. None: missing.
7. **Dismissed with no directive: no monetary award, not zero.** When the outcome is DISMISSED, the ruling has text, no
   directive amount was found, and the record is not multi-complaint, `awarded_inr` stays **blank** and
   `awarded_source = dismissed_no_directive`. The inference is blocked if the record covers several complaints or the
   ruling gives an ex-gratia or settlement sum. Disputed: a stated disallowed or balance amount, else claimed − already
   paid (method recorded).
8. **Interest is never added to principal.** A percentage that sits next to interest wording ("8% interest", "per annum")
   is not reported as `awarded_percent`. A ruling sentence with both award and interest wording sets the flag
   `interest_directed_not_extracted`. No interest is calculated (see Known limits).
9. **Flag, never fix.** Review codes are listed below.

## Awarded amount: three different states

| State | `awarded_inr` | `awarded_source` | `field_status.awarded` |
|---|---|---|---|
| Directive amount found | value | `directive` | `found` |
| Dismissed, no directive, no other complaint or ex-gratia | blank | `dismissed_no_directive` | `no_award` |
| Unknown (allowed without a readable amount, ambiguous, or not determinable) | blank | blank | `missing` or `ambiguous` |

A confirmed zero (a directive to pay Rs 0) is not produced by any rule. Amounts under ₹100 are dropped, so `0.0` never
appears in the output. A blank amount is never a zero.

## Leakage rule


Claimed, already-paid and disputed amounts come from `pre_decision_text` only.
Awarded, ex-gratia and settlement amounts come from the ruling only.

All monetary fields belong to the Finance Layer calculations. They must not be
added as predictors to the Phase 3 outcome model. Awarded, ex-gratia and
settlement amounts are used only for financial evaluation, such as recovery
ratios, and must never be used to predict the outcome.

The test `test_claimed_and_paid_never_come_from_the_ruling` checks the source
separation for claimed and paid amounts.

## Output columns

| Column | Meaning |
|---|---|
| `text_sha1`, `award_id` | Join keys |
| `claimed_inr`, `already_paid_inr`, `disputed_inr`, `awarded_inr`, `insurer_offered_inr`, `ex_gratia_inr`, `settlement_inr` | INR, or blank when missing. Blank never means zero (see the table above). |
| `disputed_method` | `stated`, `arithmetic` or `missing` |
| `awarded_source` | `directive`, `dismissed_no_directive`, or blank |
| `awarded_percent` | Percentage in a ruling sentence with no amount (for example 50%). Never an interest rate. |
| `amount_status` | `complete` (awarded, including a no-award state, and disputed known), `partial`, `ambiguous` (a core amount has several values), `missing` |
| `amount_confidence` | `high` (complete, no review), `medium`, `low` (any review reason) |
| `review_required`, `review_reasons` | Boolean and `;`-separated codes |
| `field_status`, `amount_source`, `amount_evidence` | JSON: per-field status, source, and a short award-text window (**local only**) |
| `candidates` | JSON list of every classified amount: side, class, value, keyword. No text. |
| `unit_seen` | Forms seen, for example `currency+lakh`, `slash` |
| `other_case_mentions` | Amounts skipped because their sentence cites another complaint |
| `parser_version`, `source_dataset_md5` | Provenance |

### Review codes

`allowed_without_amount`, `awarded_ambiguous`, `claimed_ambiguous`, `paid_ambiguous`, `awarded_vs_claim_minus_paid`,
`awarded_exceeds_disputed`, `ruling_covers_other_complaints`, `multiple_complaint_refs`,
`ex_gratia_unlinked_to_complaint`, `interest_directed_not_extracted`, `percentage_award_only`,
`other_complaint_refs_in_ruling`, `competing_amounts_in_ruling`, and the disputed codes. See the audit report.

## Hand-investigated cases (tests in `tests/test_amounts.py`)

| Award | Result | Note |
|---|---|---|
| A00045 | claimed 9,891; paid 8,055; disputed 1,836; awarded **blank** (`dismissed_no_directive`); offered 600 | The ₹600 release is an offer, not an award. Dismissed: no monetary award, not zero |
| A00065 | claimed 26,278; paid 8,305; disputed 17,973; awarded 17,973 | Complete |
| A01807 | disputed 4,966; awarded 4,950 | Formal directive. Training-period example; high-confidence extraction |
| A00151 | claimed 13,984; awarded blank; ₹1,13,262 not used | Ruling covers other complaints; flagged |
| A00158 | claimed 56,304; paid 41,885; disputed 14,419 (arithmetic); awarded 14,119 | ₹300 discrepancy flagged |
| A00039 | awarded 34,950; claimed ambiguous (65,384 and 38,956) | **Brief says 34,590; the text does not contain 34,590.** See below |
| A02312 | awarded **blank** (`dismissed_no_directive`) | Outcome DISMISSED, no monetary award directed. Was wrongly written as 0.0 |
| A01978 | ex-gratia **5,000**; awarded blank; claim 9,238 (facts) | Two complaints in the text: G 11.012.0145 (ex-gratia ₹5,000) and G 11.004.0163 (₹12,750 claim, dismissed). The second complaint's dismissal does not clear the first. Flagged `multiple_complaint_refs`, `ex_gratia_unlinked_to_complaint`. `case_ref` is blank in `awards_v4.csv`, so the own complaint is unknown to the extractor |
| A00391 | awarded **60,000** (directive); `awarded_percent` blank; flagged `interest_directed_not_extracted` | Principal ₹60,000. The 8% interest from 13.5.2004 is not calculated: no payment date is in the text |

**A00039 discrepancy.** The brief gives a formal award of ₹34,590. Neither the parsed fields nor the raw text cache contain
"34,590" or "34590". The only directive wording in the ruling reads "...if the complainant be made payment of Rs. 34,950",
which matches the parser's guess. The extractor follows the text. Someone should check the printed book before accepting
either figure. If the book says 34,590, the parser's text is wrong for this award.

## Known limits

- **Complaint-boundary segmentation is not solved.** The extractor recognises the dotted reference format, and it flags
  records with several complaint numbers. It does not reliably assign amounts to a complaint in a multi-complaint
  record. Where it cannot tell, it leaves the field blank (or keeps an ex-gratia candidate and flags it). Detection of
  more reference formats does not mean segmentation is done.
- **Missing or unreliable own complaint number.** `case_ref` is blank for A01978. The dotted reference in A00391's
  `case_ref` (`11.3.31233`) is not in the dotted shape, so `_ref_key` keys it on `11`. The key is then not unique, and
  it is only a weak boundary. Fixing the `case_ref` data is a dataset task.
- **Interest is not extracted.** No interest is calculated, because a payment date is needed and is usually absent.
  Records with interest are flagged, not corrected. Future enhancement: extract the interest rate and start date, and
  compute interest only when a payment date is present in the record.
- **No confirmed zero.** Dismissed complaints are "no monetary award", which is distinct from a confirmed zero. The
  extractor cannot produce a confirmed zero, so a blank amount with a source is the only dismissal state.
- Only about 30% of allowed or partly allowed awards get a directive amount. The rest are missing, not zero.
- Manual review of 100 training/validation records measured value-presence precision
  of 88.00% for claimed, 100.00% for awarded and 80.00% for disputed amounts.
  These figures use only assessable populated extractions (`Y / (Y + N)`).
  Blank fields are NA, not incorrect. This is not recall or full semantic
  field-classification accuracy. See `reports/finance/amount_audit_v1.2.md`.
- The v1.2 working dataset contains 12 manually confirmed field additions
  across 11 distinct award records, plus four claim/disputed reclassifications.
  These are targeted corrections, not an estimate of full-dataset accuracy.
- Claimed amounts that appear as two "claim of" phrases are ambiguous. The rules cannot tell them apart.
- No hosted model reads award text; the extractor is deterministic.
- Regression tests for `amounts-1.1` were initially AI-written and subsequently reviewed and adapted by Harsha. See `AI_USAGE.md`.

## Development controls and test-period exposure

### Rule freeze

The current `amounts-1.1` extraction rules and v1.2 manual corrections
are frozen. No further tuning is permitted using the current test period.
Any future changes to amount extraction rules must be developed using
2004–2012 records only.

### Test-period exposure disclosure

During development, six awards were manually investigated and binary
target class counts were examined across dataset groups. One manually
investigated award, A00131, belongs to the 2013 test period. This is
prior exposure to test-period information; the test period is not
claimed to have been completely untouched.

The binary target counts examined across groups were:

| Dataset group | Target 0 | Target 1 |
|---|---:|---:|
| Train | 1,192 | 1,557 |
| Validation | 204 | 399 |
| Test | 603 | 190 |
| Shifted | 45 | 114 |
| None | 54 | 85 |

These counts include records with a non-missing binary target.

The exposed award ID is retained locally in
`data/finance/exposed_test_awards.txt` and excluded from any future
test-year scoring.

### Accuracy reporting restrictions

The 100-record manual review contains 81 training and 19 validation
records. All 100 matched records fall within 2004–2012. The reported
value-presence precision is therefore based on the 2004–2012 hand
check only.

Any future test-year accuracy result must be labelled
"rules partly developed with test-year exposure" and must exclude A00131.
The manual-review precision figures must not be described as full
field-classification accuracy or recall.

## Reproduce

```bash
pytest -q tests/test_amounts.py
ruff check .
python3 scripts/extract_finance_amounts.py   # refuses to overwrite existing outputs; use a new versioned path to rerun
```
