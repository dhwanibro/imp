# What is growing (Mandya pilot page)

## What you see

Bars for each crop class's share of cropland with hectares: Ragi/Millet 37.6%, Fallow 25.9%, Sugarcane 21.6%, Coconut 9.5%, Paddy 5.4%, Maize 0.1%. Under each name, whether it maps to a KrishiSetu crop.

## How it feeds KrishiSetu

- Crops mapped to KrishiSetu crops (Ragi, Rice, Maize) count as **grown in the district** with their hectares.
- These areas, plus a share of the fallow, are the **starting point of the land optimiser**.
- Sugarcane and coconut (not KrishiSetu crops) are held fixed; their water demand is computed.

## Why it is there

Real land use is the baseline for any reallocation advice, and the 26% fallow is a finding in itself.

## Watch out for

- Labels are from ESA WorldCereal 2021; the ML version agrees on 92% of pixels with about 69% held-out accuracy.
- Pulses and oilseeds are not mapped as classes, so "not mapped" does not mean "not grown".

## Code

`server/static/mandya.html`; `krishi/pilot.py` → `land_current()`.
