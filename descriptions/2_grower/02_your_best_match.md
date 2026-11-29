# Your best match (grower dashboard)

## What you see

A large card for the top-ranked crop:

- An illustration for its crop group (cereal, millet, pulse, oilseed, fibre, vegetable), its name and common name (e.g. Moong, Green gram).
- **Sow in**, **Harvest**, **Takes** (months).
- Tags:
  - reliability: **Works in almost every year** / **Works in most years** / **Works in about half of years: a gamble**
  - water: **Light drinker** / **Moderate water** / **Thirsty crop**
  - **≈ N mm watering** (only if 20 mm or more)
  - **≈ ₹X/ha profit** or **Loss at MSP**
- **Why it suits you** (up to 3 reasons) and **Watch out for** (up to 2).

## How each item is calculated

| Item | Rule |
|---|---|
| Ranking | highest "match" (see the four questions) |
| Sow / harvest | first and last month of the crop's best growing window |
| Reliability | P(feasible) ≥ 0.9 / ≥ 0.7 / lower |
| Water label | FAO-56 water need < 400 mm / < 700 mm / higher |
| Watering | FAO-56 irrigation actually needed over the season, averaged over futures |
| Profit | (MSP × normal yield × relative yield) − (C2 cost × normal yield), ₹ per hectare, averaged over futures |
| Why it suits you | grown in the district (in Mandya: hectares seen by satellite); temperature score ≥ 0.9; reliability ≥ 0.9; low water need; high nutrition; good income. The reason matching your goal is listed first. |
| Watch out for | the policy conditions translated: rain covers only X% of its water (plan ~N mm of watering); not common locally; temperatures on the edge; a bad-weather year could ruin it; dry spells could cut the harvest by ~X%; doesn't cover costs at MSP; satellites showed fields running dry in these months (Mandya); no support price (Earn more only) |

## Why it is there

A grower needs one clear answer first, with the two or three facts that make it trustworthy (when, how much water, how much money) and the risks in plain words. Everything technical is translated; nothing is hidden.

## Watch out for

- "Profit" is at the government support price (MSP), which is a floor and is not procured everywhere. Market prices may differ.
- Normal yield comes from the district's history in the dataset (assumed tonnes per hectare).
- "Nothing to flag" means no condition was raised, not that there is no risk.

## Code

`server/app.py` → `grow()`, `_confidence()`, `_thirst()`; `server/static/grow.html` → `render()`, `tags()`.
