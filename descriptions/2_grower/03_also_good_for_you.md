# Also good for you (grower dashboard)

## What you see

Two smaller cards: the 2nd and 3rd ranked crops, each with sow and harvest months, duration, its first reason and first watch-out, and the same tags as the best match.

## Why it is there

A single answer is fragile: the seed may be unavailable, the grower may dislike the crop, or the top two may be nearly tied. Two alternatives give real choice and show how close the ranking is.

## How it is calculated

Exactly as for the best match (same match score, same tags), positions 2 and 3.

## Code

`server/static/grow.html` → `render()` ("Also good for you").
