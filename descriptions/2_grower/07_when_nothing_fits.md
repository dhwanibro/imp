# When nothing fits (grower dashboard)

## What you see

Instead of picks, a card: **"Nothing is likely to thrive with this much water"**, with a suggestion to give more water or start closer to the monsoon.

## When it appears

When no crop passes the water and temperature rules in at least half of the 100 futures for your start month and water level. Typical case: "Rain only" with a December start.

## Why it is there

Saying "nothing works" is better advice than recommending the least-bad crop. The suggestion points to the two inputs most likely to change the answer.

## Code

`server/app.py` → `grow()` returns no picks; `server/static/grow.html` → `render()`.
