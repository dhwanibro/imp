# Crop shortlist (policy dashboard)

## What you see

A table with one row per crop at its best sowing month, sorted by tier then expected score. Tabs filter by tier. Grey tags under each crop name are its **conditions**: hover one for the full text and the policy lever; click a row for the full scoring detail.

### Columns with the FAO-56 scorers (`fao56`, `income`)

| Column | Meaning |
|---|---|
| Tier | Recommended / With conditions / Discouraged |
| Sow → harvest | best growing window |
| P(feasible) | share of futures where it passes (bar) |
| Exp. score | average suitability, failures counted as 0 |
| Water need | FAO-56 crop water demand over the season (mm) |
| Irrigation | watering needed on top of effective rain, within the irrigation budget (mm) |
| Yield | harvest as a share of the no-stress potential (FAO-33) |
| Income /ha | (income scorer) net income per hectare at MSP after C2; hover for the bad year |
| Grown here | District / State only / No; in Mandya "Yes · N ha (satellite)" |

### Columns with the older scorers

Rain cover (share of water need covered by 80% of rain; a dot means observed satellite rain), Sat. stress (Mandya), Grown here, MSP margin (`economic`).

### Row detail (click)

FAO-56: demand, effective rain, irrigation, share of demand met, yield and Ky, where ET0 came from (measured / partly / estimated), Kc values and stage lengths, normal yield and its source level, and the FAO source note. Older scorers: window rain, water need, P(water ok), temperature score, yield prior, bad-year score.

## How "best sowing month" is chosen

Among a crop's options, those meeting the feasibility threshold come first, then the highest expected score.

## The conditions

| Tag | Raised when | Policy lever |
|---|---|---|
| Weather risk | P(feasible) < 80% | Crop insurance (PMFBY), contingency seed plan |
| Needs irrigation | effective rain covers < 85% of water need | Assured / micro-irrigation |
| Yield loss from water stress | relative yield < 85% | Protective irrigation, shorter variety |
| Not grown locally | not recorded in the district | Extension, demo plots, certified seed |
| Marginal temperature | temperature score < 0.70 | Tolerant varieties, shifted sowing |
| No MSP | crop has no MSP in the sheet | Procurement / price support |
| Thin MSP margin | MSP over C2 < 10% | Input-cost support, credit |
| Loss-making at MSP | negative income per hectare | Price or input-cost support |
| Measured water stress | Mandya: satellite stress ≥ 0.6 in its months | PMKSY micro-irrigation |
| Moderate score | no other condition, expected score < 0.50 | Agronomic review |

## Why it is there

This is the core of Deliverable 1: every crop, its best timing, how reliable it is, what it needs, what it earns, and what stands in its way.

## Watch out for

- "no MSP" = no row in the MSP sheet (rabi crops until added); "no yield data" = MSP known but no yield record for an income estimate.
- Expected scores from different scorers are not on the same scale; compare crops within one run.

## Code

`server/app.py` → `classify()`, `_shortlist()`; `server/static/policy.html` → `renderShortlist()`.
