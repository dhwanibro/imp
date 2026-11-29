# Optimised land plan (Mandya pilot page)

## What you see

A short summary of the land optimiser for Mandya at default limits: income change, irrigation change, the binding constraint and its shadow price, and a list of crops that gain or lose hectares, plus held crops with the reason. A link opens Mandya in the policy dashboard where the limits can be changed.

## What is specific to Mandya

- Today's land is the **satellite crop map**: Ragi 60,194 ha, Paddy 8,694 ha, Maize 106 ha.
- **Half of the 41,456 ha of fallow** is assumed usable.
- Sugarcane (34,550 ha) and coconut (15,144 ha) are held; their irrigation demand over Dec–May (about 923 mm/ha and 652 mm/ha with measured ET0) is reported, not optimised.
- Water is capped at today's use of the modelled crops.

## How to read the usual result

Water binds, and much of the fallow stays idle: with no more water than today, it cannot be cropped profitably. The way out is not more land but water, which is where the sugarcane finding comes in: freeing 10% of sugarcane's irrigation would irrigate a large area of a short, thrifty pulse.

For the full method, constraints and a worked example, see [`../3_policy/10_land_allocation.md`](../3_policy/10_land_allocation.md).

## Code

`krishi/allocate.py`; `krishi/pilot.py` → `land_current()`, `fixed_crop_water()`; `server/static/mandya.html` → `krishi()`.
