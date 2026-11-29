# Scenario controls (policy dashboard, top bar and Settings)

## What you see

| Control | Range | Default |
|---|---|---|
| State, District | every district in the dataset | the district with the most records (or from the URL, e.g. `/policy?state=karnataka&district=mandya`) |
| First forecast month | any month | next month |
| Horizon | 4 to 12 months | 8 |
| Irrigation per season | 0 to 1,200 mm | 350 mm |

State, District and Season starts sit in the top bar and update the advice as soon as you change them (or press **Show advice**). Horizon ("Months to look ahead") and irrigation ("Irrigation water per crop season") are in the **Settings** panel (gear icon, top right); press **Apply** there.

## What each control does

- **District**: selects the weather history, the crops recorded there, their yields, and today's land use for the optimiser. Mandya also switches on the satellite pilot.
- **First forecast month and horizon**: the window of months forecast. A crop is only tested for sowing months where its whole season fits inside the window, so a longer horizon tests more sowing months and longer crops (cotton, tur).
- **Irrigation per season**: water available to each crop on top of rain, in mm over its season.
  - With the FAO-56 scorers (`fao56`, `income`) it is an **irrigation budget**: the model waters the crop when it is short, until the budget runs out.
  - With the older scorers it is added to 80% of rain and compared with a fixed water need.

## Why it is there

A department plans for a specific district and season and knows roughly how much irrigation its command areas deliver. These are the levers it controls or can estimate.

## Watch out for

- 350 mm is a placeholder; set it from canal schedules or groundwater data where known.
- District names follow the dataset's spelling.

## Code

`server/static/policy.html` → `params()`; `server/app.py` → `RunReq`, `run()`.
