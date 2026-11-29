# Read before quoting (policy dashboard, bottom)

## What you see

A list of caveats generated from the current run, plus a collapsible "How the tiers are assigned".

## What can appear

- **Synthetic demo data**, if the real dataset was not loaded.
- **Water model sources**: FAO-56 / FAO-33, which values are proxies or assumptions, and that temperature ranges are still placeholders (FAO-56 scorers); or that the older scorers use a fully synthetic crop table.
- **Where ET0 came from**: measured (Mandya, Dec–May) or Blaney-Criddle (±20–25%).
- **How income is computed** and its assumptions (CACP all-India C2; yield units).
- **Weather models are climatology**, and the dataset has seasons, not months.
- **Rainfall unit assumed** for this run.
- **ML skill check** (`ml_yield`): held-out error vs the naive baseline, and whether to trust it.
- **MSP coverage**: which crops have no MSP.
- **Not modelled yet**: price falling with supply; block-level groundwater.

The tier section states every threshold used.

## Why it is there

Numbers from this dashboard will end up in a report or a meeting. This panel travels with them and states exactly what they rest on, so no one over-reads a placeholder.

## Code

`server/static/policy.html` → `renderCaveats()`, `renderTierRules()`.
