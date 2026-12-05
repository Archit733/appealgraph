# Rules and policy wording: sources and dates (Phase 4)

Public reference documents for the clause table. They are not cases, so the "Ombudsman data only" rule for labelled cases does not apply. Nothing private was sent anywhere to find them.

**Rule:** a clause's wording is only used for awards from the period it was in force. Newer wording is never used for older awards.

## Rules and regulations

| Document | In force | Reference | Source | Status |
|---|---|---|---|---|
| Redressal of Public Grievances Rules, 1998 | 1998 → 25 Apr 2017 | Replaced by the Insurance Ombudsman Rules, 2017 | [Ministry of Finance](https://financialservices.gov.in/beta/sites/default/files/2025-09/The-Insurance-Ombudsman-Rules-2017%20-Last-amended-on-18.5.2021.pdf) | Official |
| IRDA (Health Insurance) Regulations, 2013 | 16 Feb 2013 → 18 Jul 2016 | IRDA/Reg./14/72/2013 | [IRDAI](https://irdai.gov.in/document-detail?documentId=380926) | Official. IRDAI listings also show 18 Mar and 15 Apr 2013; these look like listing dates |
| IRDAI (Health Insurance) Regulations, 2016 | 18 Jul 2016 → | | [Parliament record](https://eparlib.sansad.in/bitstream/123456789/796076/1/17_Subordinate_Legislation_4.pdf) | Official |
| Insurance Ombudsman Rules, 2017 | 25 Apr 2017 → | G.S.R. 413(E) | [Ministry of Finance](https://financialservices.gov.in/beta/sites/default/files/2025-09/The-Insurance-Ombudsman-Rules-2017%20-Last-amended-on-18.5.2021.pdf), [CIO](https://cioins.co.in/notification/Ombudsman%20Rules,%202017.pdf) | Official |

## Policy wording (downloaded, kept locally in `data/reference/policy_wordings/`, not in Git)

| File | Insurer | Period | Source | md5 |
|---|---|---|---|---|
| `oriental_mediclaim_individual_2013-14.pdf` | Oriental | 2013–14 | [IRDAI](https://irdai.gov.in/documents/37343/931203/Mediclaim+Insurance+Policy+(Individual)_2013-2014.pdf/1bb7ef67-1aab-9253-5994-f48bfbd973b8?version=1.1&t=1668249935501&download=true) | `f17590e2657f8d2830bf4c3d3c6b1559` |
| `oriental_mediclaim_individual_2015-16.pdf` | Oriental | 2015–16 | [IRDAI](https://irdai.gov.in/documents/37343/931203/Oriental_MEDICLAIM+INSURANCE+POLICY+(INDIVIDUAL)-+Policy+Wording_2015-2016.pdf/6c3e1ce1-e21c-ae17-cdfb-dbf76d2f2859?version=1.1&t=1668410299882&download=true) | `7917f30f29bd5003524344aab2faaaa6` |

To get them: download from the links above into `data/reference/policy_wordings/` and check the md5.

## Not found

| Wording | What we tried | What we use instead |
|---|---|---|
| Standard Mediclaim wording before 2012 (the 2007 version), which most 2004–11 awards were decided under | Insurer and IRDAI websites (only newer versions), Internet Archive copies of the New India, United India, Oriental and IRDA sites for 2004–2012 (no Mediclaim policy PDFs saved) | The clause **meaning** (the numbers are standard across the public insurers) plus the wording quoted inside the awards. The table marks the wording "not found for this period" |
| New India Mediclaim 2012 | Listed on `old.irdai.gov.in`, which no longer exists; no Internet Archive copy | Same as above |

## The clause table

`scripts/build_clause_table.py` builds `data/reference/clause_table.csv` (local only), 185 rows:

| Kind | Rows | What it holds | Used by `clause_wording`? |
|---|---|---|---|
| official | 166 | Every numbered clause of the two Oriental wordings, with its period | Yes |
| quoted | 14 | Wording quoted inside 2005–2011 awards, checked by hand (Archit marked 14 of 15 as real policy wording), with the award's date | No: shown as evidence with its date; no period is claimed |
| meaning | 5 | What 4.1, 4.2, 4.3, 4.8 and 4.10 meant in the old standard Mediclaim | No: a meaning, not wording |

**Same number, different meaning.** Clause numbers in chapters 4 (exclusions) agree across the versions we have, but numbers in chapters 2 and 5 change. A clause number alone is safe for chapter 4; for others, check the period.

## What the clause numbers mean (public insurers' Mediclaim)

| Clause | Meaning | Details that change by insurer and year |
|---|---|---|
| 4.1 | Pre-existing disease excluded | How long: for example 48 months (New India 2012), 4 years (Oriental 2013–14) |
| 4.2 | Illness in the first 30 days excluded | Accidents are usually not excluded |
| 4.3 | Named illnesses excluded in the first year(s) (cataract, hernia, piles and others) | The list and the waiting period |
| 4.8 | Convalescence, general debility, rest cure, congenital external disease and similar excluded (Oriental 2013–16 wording; the handoff grouped it with hospitalisation) | |
| 4.10 | Hospital stay mainly for tests or evaluation (diagnostic only) excluded | |
| 5.3, 5.4 | Late notice, or late claim papers (old standard Mediclaim) | **The numbers change:** in Oriental's 2013–14 wording, 5.3 is the free-look period, 5.4 premium payment, and notice / claim papers are 5.5 / 5.6 |
| 2.x | Definitions | **The numbers change between versions:** for example 2.3 is the hospitalisation period in Oriental 2013–14 but "any one illness" in 2015–16 |
