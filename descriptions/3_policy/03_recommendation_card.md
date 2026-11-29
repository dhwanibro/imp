# Recommendation card (policy dashboard, top left)

## What you see

The single best crop and sowing month for the district, with:

- sow and harvest months and its tier badge;
- **P(feasible)**: share of futures in which it passes;
- **Expected score**: average suitability across futures (failures count as 0);
- **Bad-year score**: 10th percentile of that;
- **MSP over C2** (when an MSP is known): how far the support price sits above full cost per quintal.

Warnings appear if nothing reaches the feasibility threshold ("best of a bad lot") or the requested district was not found.

## How it is chosen

The option (crop × sowing month) with the highest expected score among those with P(feasible) ≥ the threshold. If none qualifies, the highest expected score overall, flagged.

## Why it is there

Officials scanning the page need one answer first. The three numbers underneath say how much to trust it: how often it works, how good it is on average, how bad a bad year is.

## Watch out for

The headline is the best *option*; it can still carry conditions (e.g. needs irrigation). Check its tier badge and the shortlist.

## Code

`krishi/scoring/aggregate.py` → `best_option()`; `server/static/policy.html` → `render()`.
