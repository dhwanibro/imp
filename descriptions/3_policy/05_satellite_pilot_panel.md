# Satellite pilot panel (policy dashboard)

## What you see

A green panel, shown only for a pilot district (currently **Mandya**), headed "Satellite pilot active", with numbered findings and a link to the Mandya page.

## What the findings are

Generated from the satellite data each run, for example:

1. The share of cropland lying fallow, and which low-water crops that pass the tests could use it.
2. Sugarcane's share of cropland against the number of 8-day periods when most cropland was in critical irrigation need.
3. The anchor crop (Ragi, 38%).
4. Sugarcane's irrigation demand over December to May (FAO-56 with measured evaporation), and how much land of a thrifty crop the water from 10% of it could irrigate.
5. The driest month (moisture stress, rain, crop demand).

## What "pilot active" changes on this page

- With the FAO-56 scorers, **measured ET0** replaces the estimate for December to May.
- Satellite-mapped crops count as grown in the district, with hectares under "Grown here".
- The land optimiser starts from the satellite crop map plus usable fallow.
- A "Measured water stress" condition can appear.

## Why it is there

So that someone planning Mandya on the policy page sees the measured context, without having to switch to the pilot page.

## Code

`krishi/pilot.py` → `findings()`; `server/static/policy.html` → `renderPilot()`.
