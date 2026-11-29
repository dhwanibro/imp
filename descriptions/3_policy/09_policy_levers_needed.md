# Policy levers needed (policy dashboard)

## What you see

A numbered list of government interventions, each with "Unlocks N crops: …", ordered by how many crops it unlocks.

## How it is calculated

Take every crop in the **With conditions** tier. Each of its conditions maps to a lever (see the crop shortlist). Count, for each lever, how many conditional crops need it, and list them.

## Why it is there

This is the bridge to **Deliverable 2**, the advisory brief. The proposal argues that recommendations alone are not enough; the state has to remove specific barriers. This list says which barriers matter most here: the lever that unlocks the most crops is where support buys the most diversification.

## How to use it in the brief

1. Take the top two or three levers as the headline interventions for the district.
2. For each, name the crops it unlocks and the scheme that delivers it (PMKSY, PMFBY, extension through KVKs, procurement).
3. Cross-check with the land allocation panel: if water is the binding constraint there, irrigation levers should lead.

## Watch out for

A crop needing three levers counts once under each, so the list measures breadth, not cost. The lever wording and the condition thresholds are team judgement calls (`LEVERS`, `TIER_RULES` in `server/app.py`).

## Code

`server/static/policy.html` → `renderLevers()`.
