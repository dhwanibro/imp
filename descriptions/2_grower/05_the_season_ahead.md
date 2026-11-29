# The season ahead (grower dashboard)

## What you see

Eight tiles, one per month: a blue bar for rainfall with the amount in mm, and the average temperature.

## How it is calculated

The central forecast of the `bootstrap` weather model for the district: the 15-year trend of each season's rainfall and temperature, spread over calendar months, with rainfall converted to mm per month. (The 100 futures scatter around this central line; the tiles show the centre.)

## Why it is there

It explains the recommendation. When a grower sees that February has almost no rain, "plan to water it" and "sow in March instead" make sense.

## Watch out for

- This is "what these months are usually like here", not a weather forecast for specific dates.
- The dataset records seasons, not months, so months in the same season often show identical values.

## Code

`server/static/grow.html` → `render()`; forecast from `server/app.py` → `grow()`.
