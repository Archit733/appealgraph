# Datasheet: Ombudsman health awards, v1

**Built:** 1 Dec 2026, `scripts/parse_synopses.py` v3 (v3.1 re-keys Kochi awards on complaint number; re-run before freezing v2).

## Source

- Public Insurance Ombudsman synopsis books on cioins.co.in, folders `GIC/mediclaim`, `GIC/groupmediclaim`, `GIC/overseasmediclaim`.
- 47 PDFs found by `scripts/probe_books.py`; 44 parsed; 3 scanned books skipped (no text layer).
- The awards archive page now redirects to the homepage, and recent awards are downloadable only by the complainant (OTP), so nothing after 2017 is publicly available.

## Contents

| Item | Value |
|---|---|
| Awards | 4,829 (4,764 health-related); 695 duplicates removed |
| Offices | 12 (Ahmedabad 1,443; Mumbai 665; Kochi 489; Kolkata 435; Delhi 360; Chennai 318; others smaller; 607 unknown) |
| Years | 2004–2014 continuous; 2015 missing; 160 awards in 2016–17 |
| Insurers | New India 1,453; United India 1,140; National 793; Oriental 744; private insurers about 13% |
| Field fill (health rows) | case ref 97%, insurer 99.9%, award date 93%, usable year 97%, claimed amount 26%, awarded amount 17% |
| Unsplit rows | 363 with no clean facts/decision split; excluded from training |

## Labels (v1 = heuristic guesses, not yet audited)

- `outcome_guess`: dismissed 1,791; allowed 1,382; partly allowed 472; unknown 1,026; others small.
- `reason_guess`: pre-existing disease 964; hospitalisation not needed 706; exclusion 443; reasonable and customary 424; waiting period 415; misrepresentation 324; documents 264; unknown 1,129.
- Phase 2 replaces these with audited labels and measured accuracy.

## Known limits

1. **Selection bias:** only disputes that reached the ombudsman.
2. **Author framing:** the facts are the ombudsman's own post-decision summary; framing may lean toward the outcome. Phase 3 compares a structured-fields-only model to measure this.
3. **Period:** 2004–2017 rules; not current regulation.
4. **Concentration:** four public-sector insurers make up 87%; Ahmedabad about 30%.
5. **Redaction:** complainant names are replaced with `[NAME]`; patient, doctor and hospital names may remain. Do not publish raw rows.
