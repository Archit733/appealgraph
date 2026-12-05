# Finance amounts: method, provenance and limits (Phase B)

Scope: `src/appealgraph/finance/amounts.py`, built by `scripts/extract_finance_amounts.py` into
`data/finance/finance_amounts.csv` (git-ignored). Joins to `data/awards_v4.csv` on `text_sha1`. The shared dataset is
not modified.

## Method

1. **Find money.** Every `Rs`, `₹`, `INR`, `Rupees` amount, `/-` amount, and bare `N lakh` / `N crore` amount.
   Indian and Western comma grouping, decimals, lakh/crore. Values under ₹100 are dropped as typos.
2. **Split sentences** on full stops followed by a capital, and on line breaks. Abbreviations (Rs., Mr., No.) do not split.
3. **Find complaint references** in each sentence. An amount belongs to another complaint when the nearest complaint
   number before it is not this award's own. Such amounts are counted, never used.
4. **Classify each amount** from the words in its own comma-clause:
   - In the ruling, directive wording ("directed to pay", "payment of", "made payment of") wins.
   - Otherwise the nearest keyword decides: award, offer, ex-gratia, settled (= paid in the facts), disallowed/balance,
     then weaker claim, bill and assessed words.
   - Limit and premium wording ("sum insured", "per day", "policy for") is ignored.
   - Releasing a sum the insurer already offered is an offer, not an award.
5. **Resolve one value per type.** One distinct value: found. Several: ambiguous, with candidates kept. None: missing.
   Dismissed complaint with no directive: awarded = 0, source recorded. Disputed: a stated disallowed or balance amount,
   else claimed − already paid (method recorded).
6. **Flag, never fix.** Review codes: `allowed_without_amount`, `claimed_ambiguous`, `awarded_vs_claim_minus_paid`,
   `awarded_exceeds_disputed`, `ruling_covers_other_complaints`, `percentage_award_only`, and others (see the audit report).

## Leakage rule

Claimed, already-paid and disputed amounts come from `pre_decision_text` only. They may be predictors. Awarded,
ex-gratia and settlement amounts come from the ruling only. They are labels for recovery ratios and must never be used to
predict the outcome. The test `test_claimed_and_paid_never_come_from_the_ruling` pins the first half.

## Output columns

| Column | Meaning |
|---|---|
| `text_sha1`, `award_id` | Join keys |
| `claimed_inr`, `already_paid_inr`, `disputed_inr`, `awarded_inr`, `insurer_offered_inr`, `ex_gratia_inr`, `settlement_inr` | INR, or blank when missing. Never 0 unless it is a dismissed zero (see `awarded_source`). |
| `disputed_method` | `stated`, `arithmetic` or `missing` |
| `awarded_source` | `directive`, `dismissed_no_directive`, or blank |
| `awarded_percent` | Percentage in a ruling sentence with no amount (for example 50%) |
| `amount_status` | `complete` (awarded and disputed known), `partial`, `ambiguous` (a core amount has several values), `missing` |
| `amount_confidence` | `high` (complete, no review), `medium`, `low` (any review reason) |
| `review_required`, `review_reasons` | Boolean and `;`-separated codes |
| `field_status`, `amount_source`, `amount_evidence` | JSON: per-field status, source, and a short award-text window (**local only**) |
| `candidates` | JSON list of every classified amount: side, class, value, keyword. No text. |
| `unit_seen` | Forms seen, for example `currency+lakh`, `slash` |
| `other_case_mentions` | Amounts skipped because their sentence cites another complaint |
| `parser_version`, `source_dataset_md5` | Provenance |

## Six hand-investigated cases (tests in `tests/test_amounts.py`)

| Award | Result | Note |
|---|---|---|
| A00045 | claimed 9,891; paid 8,055; disputed 1,836; awarded 0 (dismissed); offered 600 | The ₹600 release is an offer, not an award |
| A00065 | claimed 26,278; paid 8,305; disputed 17,973; awarded 17,973 | Complete |
| A00131 | ex-gratia 4,000; awarded blank; claimed ambiguous (66,766 and 13,652) | Flagged |
| A00151 | claimed 13,984; awarded blank; ₹1,13,262 not used | Ruling covers other complaints; flagged |
| A00158 | claimed 56,304; paid 41,885; disputed 14,419 (arithmetic); awarded 14,119 | ₹300 discrepancy flagged |
| A00039 | awarded 34,950; claimed ambiguous (65,384 and 38,956) | **Brief says 34,590; the text does not contain 34,590.** See below |

**A00039 discrepancy.** The brief gives a formal award of ₹34,590. Neither the parsed fields nor the raw text cache contain
"34,590" or "34590". The only directive wording in the ruling reads "...if the complainant be made payment of Rs. 34,950",
which matches the parser's guess. The extractor follows the text. Someone should check the printed book before accepting
either figure. If the book says 34,590, the parser's text is wrong for this award.

## Known limits

- Only about 30% of allowed or partly allowed awards get a directive amount. The rest are missing, not zero.
- Precision is not measured yet. The review sample is for a hand check.
- Claimed amounts that appear as two "claim of" phrases are ambiguous. The rules cannot tell them apart.
- No hosted model reads award text; the extractor is deterministic.

## Reproduce

```bash
pytest -q tests/test_amounts.py
ruff check .
python3 scripts/extract_finance_amounts.py   # refuses to overwrite existing outputs
```
