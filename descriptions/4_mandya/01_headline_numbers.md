# Headline numbers (Mandya pilot page, top)

## What you see

| Tile | Value (Rabi 2024-25) | Meaning |
|---|---|---|
| Cropland mapped | 1,60,144 ha | cropland in the district at 250 m resolution |
| Lying fallow | 26% (41,456 ha) | cropland with no crop detected in Rabi |
| Mean moisture stress | 0.67 | 0 = wet, 1 = dry, district average at CropVision's reference date |
| Rain vs crop demand | 381 / 593 mm | season rainfall against crop water demand (ETc), summed over the 23 eight-day periods (Dec–May) |
| Critical periods | 16 / 23 | 8-day periods in which at least half the cropland was in critical irrigation need |

## How it is calculated

From CropVision's statistics, imported by `tools/import_bah2026.py`. Shares of irrigation urgency are recomputed over **cropland** (CropVision reports them over the whole district grid, including forest and towns).

## Why it is there

Five numbers summarise the district's situation: a lot of idle land, crops short of water most of the season, and demand far above rainfall.

## Watch out for

One season only. Crop demand comes from CropVision's crop map and FAO-56 coefficients.

## Code

`server/static/mandya.html` → `init()`; data in `data/mandya/pilot.json`.
