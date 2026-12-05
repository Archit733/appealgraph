# Drift study: details (one-time run)

Written by `scripts/drift_study.py`; logged in `docs/test_runs.md` as "drift study: input mix (office, reason, insurer, policy type)".
Inputs only: no outcomes and no model scores. Drift: 0 = same mix, 1 = completely different.

| period | awards | source books |
|---|---|---|
| 2004-10 | 2749 | 31 |
| 2013-14 | 738 | 5 |
| 2016-17 | 139 | 1 |

### 2013-14 compared with 2004-10

| field | drift | biggest changes (share before → now) |
|---|---|---|
| office | 0.61 | (not known) 6% → 56%; MUMBAI 22% → 1%; KOCHI 11% → 0% |
| reason | 0.28 | RNC 5% → 22%; PED 27% → 11%; HOSP 16% → 8% |
| insurer | 0.17 | New India Assurance 35% → 26%; United India Insurance 23% → 29%; Star Health 0% → 4% |
| policy type | 0.08 | individual 87% → 95%; group 12% → 5%; overseas 1% → 0% |

### 2016-17 compared with 2004-10

| field | drift | biggest changes (share before → now) |
|---|---|---|
| office | 0.61 | AHMEDABAD 27% → 64%; KOCHI 11% → 35%; MUMBAI 22% → 1% |
| reason | 0.26 | PED 27% → 7%; RNC 5% → 13%; (not known) 18% → 24% |
| insurer | 0.28 | New India Assurance 35% → 17%; Star Health 0% → 6%; United India Insurance 23% → 17% |
| policy type | 0.13 | individual 87% → 100%; group 12% → 0%; overseas 1% → 0% |

### 2016-17 compared with 2013-14

| field | drift | biggest changes (share before → now) |
|---|---|---|
| office | 0.68 | (not known) 56% → 0%; KOCHI 0% → 35%; AHMEDABAD 30% → 64% |
| reason | 0.22 | RNC 22% → 13%; DOCS 9% → 1%; HOSP 8% → 14% |
| insurer | 0.29 | United India Insurance 29% → 17%; New India Assurance 26% → 17%; National Insurance 14% → 21% |
| policy type | 0.05 | group 5% → 0%; individual 95% → 100% |
