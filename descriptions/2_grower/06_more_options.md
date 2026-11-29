# More options (grower dashboard)

## What you see

Every other crop that passes, one row each: illustration, name, common name, sowing month and duration, a water tag, and a **% match** bar. Six are shown; **Show all** reveals the rest.

## How it is calculated

Same match score as the top picks (see the four questions), as a percentage. 100% would equal the best possible fit for your goal.

## Why it is there

Completeness without clutter: the grower can see that a crop they had in mind is possible but ranks lower, and why (water tag, match).

## Watch out for

Crops that fail in more than half of the futures are not listed at all. Use the policy dashboard to see them and why they fail.

## Code

`server/static/grow.html` → `render()` ("More options").
