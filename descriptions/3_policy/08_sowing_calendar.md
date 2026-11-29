# Sowing calendar (policy dashboard)

## What you see

A grid: crops down the side, possible sowing months across the top. Each cell's blue shade is the **expected score** of sowing that crop in that month (darker = better). **Hatched** cells are below the feasibility threshold. **Blank** cells mean the crop's season would run past the forecast horizon. The **outlined** cell is the headline recommendation. Hover a cell for its score, P(feasible) and tier.

## How it is calculated

Every (crop, sowing month) option the scorer evaluated, coloured on a single-hue scale from 0 to the run's highest expected score.

## Why it is there

The shortlist shows only each crop's best month. The calendar shows the **sowing window**: how much a one-month delay costs, and which crops tolerate late sowing. That matters when the monsoon is late or seed arrives late.

## Watch out for

The colour scale is relative to the best option in this run, so shades are not comparable between runs.

## Code

`server/static/policy.html` → `renderHeat()`.
