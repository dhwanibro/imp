# What this changes in KrishiSetu (Mandya pilot page)

## What you see

- The settings of the run: `bootstrap` weather, `income` scorer, 200 mm irrigation per season, from next month.
- **Numbered findings** (fallow and low-water crops; sugarcane share and critical periods; the anchor crop; sugarcane's water and what 10% of it could irrigate; the driest month).
- A table of the top non-discouraged crops: tier, sowing month, **ET0** (measured / partly measured / estimated), water need, irrigation, yield, income per hectare, hectares mapped today.

## How the satellite data changes the result

| | Ordinary district | Mandya |
|---|---|---|
| ET0 in the water balance | Blaney-Criddle estimate | measured for Dec–May |
| Rain | weather model, 100 futures | the same (one season of satellite rain is not enough to plan on) |
| Grown here | dataset | satellite map with hectares |
| Land baseline | dataset | satellite map + fallow |

"Partly measured" means the crop's season runs past May, so later months use the estimate.

## Why 200 mm

Mandya's Rabi crops rely heavily on canal and well water, but supply is limited (most cropland was in critical need for 16 of 23 periods). 200 mm is a deliberately tight budget so the table shows which crops cope.

## Code

`server/static/mandya.html` → `krishi()`; `krishi/pilot.py`, `krishi/scoring/fao56.py`.
