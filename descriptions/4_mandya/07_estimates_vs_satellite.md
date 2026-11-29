# How KrishiSetu's estimates compare with the satellite (Mandya pilot page)

## What you see

- **Left:** monthly rain measured by satellite (CHIRPS, blue) against KrishiSetu's weather model (orange bar = mean of 100 futures, line = 10th–90th percentile).
- **Right:** measured ET0 (ERA5, FAO-56, blue) against KrishiSetu's Blaney-Criddle estimate from its modelled temperature (orange).
- A sentence: in how many months satellite rain fell inside the model's range, and the average ET0 error in percent.

## How it is calculated

The `bootstrap` weather model is run for the same calendar months as the satellite season (Dec–May). Rain is compared directly; ET0 is computed from the model's temperatures with Blaney-Criddle at Mandya's latitude.

## Why it is there

It is the one place where KrishiSetu's estimates can be checked against independent measurement. The ET0 comparison is why Mandya uses the measured ET0. The rain comparison shows whether the model's uncertainty band is realistic.

## How to read it

- Rain inside the band in most months: the model's range is honest. Outside in dry months: the model under-represents droughts.
- A positive ET0 percentage means Blaney-Criddle over-estimates; negative means under-estimates (typical in hot, dry, sunny months).

## Watch out for

**One season.** A miss mixes model error with that particular year's weather; this is a sanity check, not a validation. On sample data the comparison is meaningless (the sample weather is synthetic).

## Code

`server/app.py` → `_validate()`; `server/static/mandya.html` → `validation()`, `pairChart()`.
