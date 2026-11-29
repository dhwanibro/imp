# Your growing calendar (grower dashboard)

## What you see

A month-by-month strip for the top three crops: a **terracotta** cap for the sowing month, **green** for growing months, a **yellow** cap for the harvest month. Columns are the 8 forecast months.

## Why it is there

Timing is the most practical part of the advice, and seeing the three options side by side shows which ones overlap, which leave the land free earlier, and whether two could follow each other.

## How it is calculated

Each crop's best sowing month and its season length (months, from the FAO-56 stage lengths). Purely a layout of those dates.

## Watch out for

Months are calendar months; the model does not resolve dates within a month.

## Code

`server/static/grow.html` → `render()` (calendar section).
