# Model comparison (policy dashboard)

## What you see

Appears after clicking **Compare models**: a table with one row per weather model × scorer (up to 15), showing the crop each combination picks, its sowing month, P(feasible), expected score, and the weather backtest (temperature MAE, rainfall MAE, rainfall cov80). Below it, a tally: "Bajra picked by 6 of 15".

## How it is calculated

The same district and settings are run through every combination. Scorers that need the MSP sheet are skipped if it is missing.

## Why it is there

To show the recommendation is robust (or not) to modelling choices. If most combinations pick the same crop, the answer does not hinge on one modelling assumption. If they disagree, that disagreement is itself a finding, and the backtest columns say which weather model to trust.

## How to read it

- Prefer the weather model whose **cov80 is nearest 0.80** with comparable MAE.
- Do not compare expected scores across scorers: each scorer's scale differs. Compare which crop they pick.
- `ml_yield` rows count only if its skill check passes (see "Read before quoting").

## Code

`server/app.py` → `compare()`; `server/static/policy.html` → `renderCompare()`.
