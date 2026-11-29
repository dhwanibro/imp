# Water through the season (Mandya pilot page)

## What you see

- **Left:** monthly rain (blue) against crop water demand, ETc (orange), December to May.
- **Right:** moisture stress every 8 days (orange line), with KrishiSetu's flag at 0.60 (dashed).
- Hover for ETo, soil moisture and the share of cropland in critical need.

## How it is calculated

CropVision's 23 eight-day periods, summed (rain, ETc) or averaged (stress, ETo, soil moisture) by calendar month in `tools/import_bah2026.py`.

## Why it is there

It shows the shape of the problem: almost no rain from January to March while demand peaks in February (stress 0.94), then relief with the April–May pre-monsoon rains. That is why short crops sown into April–May do well in the model and crops peaking in February struggle.

## How KrishiSetu uses it

- Monthly **ETo** (measured reference evapotranspiration) replaces the Blaney-Criddle estimate in the FAO-56 water balance for these months.
- The **stress** in a crop's months raises the "Measured water stress" condition when ≥ 0.6.

## Watch out for

One season. CropVision's separate "deficit" figure is sometimes larger than crop demand (May), which is physically inconsistent, so KrishiSetu does not use it.

## Code

`server/static/mandya.html` → `drawWater()`, `drawStress()`.
