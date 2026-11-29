# The four questions (grower dashboard, left side)

## What you see

1. **Where is your land?** State and district dropdowns.
2. **When do you want to start?** Chips for the next six months.
3. **How much water can you give it?** Four cards: Rain only, A little, Regular, Plenty.
4. **What matters most to you?** Best harvest, Save water, Most nutritious, Easiest to grow, Earn more.

Results on the right update after every click. No "Run" button.

## How each answer is used

| Question | Becomes | Effect |
|---|---|---|
| Location | the district passed to the model | its weather history, which crops are grown there, its yields; in Mandya also satellite data |
| Start month | first month of an 8-month forecast | every crop is tested for every sowing month whose whole season fits in those 8 months |
| Water | irrigation budget per crop season: **Rain only = 0 mm, A little = 150 mm, Regular = 350 mm, Plenty = 700 mm** | the FAO-56 water balance waters the crop when it is short, until this budget is used up |
| Goal | how the passing crops are re-ranked | see below |

**Goal re-ranking.** For each crop that passes in at least half of the 100 futures, its best sowing month is taken, then:

```
Best harvest:  match = expected score / best expected score
Other goals:   match = 0.5 × (expected score / best expected score) + 0.5 × goal fit
```

| Goal | Goal fit (0 to 1) |
|---|---|
| Save water | 1 for the least thirsty passing crop, 0 for the thirstiest (FAO-56 water need) |
| Most nutritious | the crop's indicative nutrition score (pulses, millets high; cotton excluded) |
| Easiest to grow | average of: already grown locally (1 / 0.6 / 0.2), short season (3 months best), reliability |
| Earn more | income per hectare relative to the best-earning passing crop (no income figure = 0.3) |

## Fixed choices (the grower is never asked to pick a model)

`bootstrap` weather with 100 futures, 8-month horizon, `income` scorer (FAO-56 water balance + income at MSP), or `fao56` if the MSP sheet is missing. Crops must pass in at least 50% of futures.

## Why it is designed this way

- The water question is in **everyday terms** because a grower knows "I water every week", not "350 mm per season". The four levels map to rough seasonal amounts: none, occasional, weekly, borewell/canal.
- The goals are the proposal's "selected objectives": profitability, sustainability, nutritional value, cultivation preference.
- The 50/50 blend keeps suitability in play so a goal never promotes a crop that barely survives.
- Results update instantly because experimenting ("what if I start in March?") is how people actually decide.

## Watch out for

- The water levels are judgement calls (`WATER_LEVELS` in `server/app.py`).
- Nutrition scores are indicative placeholders until replaced with NIN's food composition tables.
- If you click quickly, only the latest request is shown (earlier ones are discarded).

## Code

`server/static/grow.html` (questions, rendering), `server/app.py` → `grow()`, `GOALS`, `WATER_LEVELS`, `CROP_PROFILE`.
