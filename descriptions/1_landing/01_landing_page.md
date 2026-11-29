# Landing page (`/`)

## What you see

- A headline ("Grow the right crop, at the right time") and a one-paragraph description of what KrishiSetu does.
- Two large cards: **"I want to grow something"** (opens the grower dashboard) and **"I plan for a district"** (opens the policy dashboard).
- A green banner for the **Mandya satellite pilot**.
- **How it works** in three steps: forecast the season, test every crop, rank what survives.
- Navigation at the top: For growers · For policymakers · Mandya pilot.

## Why it is there

The proposal describes two audiences with different needs: state bodies that plan for a district (Deliverables 1 and 2) and individual users choosing for themselves. Mixing them on one screen made both worse, so the landing page sends each to the view built for them. The three-step explainer gives a first-time viewer (an examiner, a farmer, an official) the method in fifteen seconds.

## How it is built

Static page, no calculations: `server/static/index.html`, styles in `server/static/krishi.css`. The illustration is drawn in SVG.

## Watch out for

Nothing on this page is data-driven, so it never shows the sample-data banner; the other pages do.
