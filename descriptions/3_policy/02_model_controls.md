# Model controls (policy dashboard, Settings panel)

## What you see

| Control | Options | Default |
|---|---|---|
| Weather model | `linear_trend`, `ar_trend`, `bootstrap` | `bootstrap` |
| Crop scorer | `rule_based`, `ml_yield`, `economic`, `fao56`, `income` | `income` |
| Weather futures | 20 to 300 (hidden for `linear_trend`) | 100 |
| Min. feasibility to recommend | 30% to 95% | 50% |

They live in the **Settings** panel (gear icon, top right of the policy page), under "Models (advanced)", so non-technical users never need to see them. A one-line description under each dropdown says what the choice does. **Apply** re-runs; **Compare models** runs every combination. In the panel "Weather futures" is labelled "Simulated seasons" and the feasibility threshold "How sure before recommending".

## The choices, briefly

**Weather models** (how the coming season is simulated):

- `linear_trend`: the 15-year trend only; one future, no uncertainty.
- `ar_trend`: trend plus year-to-year wobble that persists a little from one year to the next; 100 futures.
- `bootstrap`: trend plus the deviations of a randomly chosen real past year, all variables together; 100 futures. **Default**, because it keeps hot-and-dry years hot *and* dry.

**Crop scorers** (how each crop is tested and ranked):

- `rule_based`: fixed water need vs 80% of rain + irrigation; temperature, humidity, wind, local history, yield history.
- `ml_yield`: adds a gradient-boosting yield model; trust it only if it beats its baseline (shown in "Read before quoting").
- `economic`: adds MSP over C2 per quintal.
- `fao56`: FAO-56 month-by-month crop water balance with FAO-33 yield loss.
- `income`: `fao56` plus income per hectare at MSP. **Default**, and the only one that enables the land allocation optimiser.

**Weather futures**: more futures give smoother probabilities but take longer.

**Min. feasibility**: a crop must pass in at least this share of futures to be recommended, to be the headline pick, or to enter the optimiser. Raise it to be more cautious.

## Why it is there

The models are interchangeable by design so they can be compared and the team can show what each upgrade changes. The defaults are the most realistic combination.

## Code

`server/static/policy.html` (`WM_HINT`, `SC_HINT`); models in `krishi/weather/` and `krishi/scoring/`.
