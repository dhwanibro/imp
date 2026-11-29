# Banners and tags (grower dashboard)

## Sample data banner

Yellow strip under the navigation: "Sample data. These suggestions come from test data…". Shown when the server could not load the real dataset and fell back to synthetic data. Do not quote numbers while it is visible.

## "Uses satellite data for this district" tag

Shown next to the district name for **Mandya**. It means:

- the water model uses **measured** evaporation (ET0) for December to May instead of an estimate;
- crops the satellite saw growing are counted as grown locally, with their hectares in "Why it suits you";
- "Watch out for" can include "Satellites showed fields here running dry in these months last season".

The tag links to the Mandya pilot page.

## Code

`server/static/grow.html`; satellite logic in `krishi/pilot.py` and `krishi/scoring/fao56.py`.
