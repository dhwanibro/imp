# Tier counts (policy dashboard, top right)

## What you see

Three tiles: how many crops are **Recommended**, **With conditions**, and **Discouraged**.

## How it is calculated

Each crop is counted once, at its best sowing month (the same rows as the crop shortlist). The tier rules:

| Tier | Rule |
|---|---|
| Discouraged | P(feasible) below the threshold, or expected score below 0.20 |
| Recommended | P(feasible) ≥ 0.80, expected score ≥ 0.50, and no conditions |
| With conditions | everything else |

## Why it is there

The proposal asks for exactly these three categories. The counts give the district's overall picture at a glance: many conditional crops means the bottleneck is support (irrigation, extension, prices), not biology.

## Watch out for

In a dry season almost every crop needs some irrigation, so "Recommended" is often 0. That is accurate for Rabi in water-stressed districts, not a bug. Thresholds are team judgement calls (`TIER_RULES` in `server/app.py`).

## Code

`server/app.py` → `classify()`, `_shortlist()`.
