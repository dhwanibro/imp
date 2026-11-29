# The district from above (Mandya pilot page, map)

## What you see

A map of Mandya with switchable layers: **Crop type**, **Irrigation urgency**, **Rainfall**, **Greenness (NDVI)**, **Surface water**. A legend for the active layer and an opacity slider. Each pixel is 6.25 ha (250 m × 250 m).

## What each layer is

| Layer | Source | Reads as |
|---|---|---|
| Crop type | ESA WorldCereal + WorldCover labels | Paddy, Sugarcane, Maize, Ragi/Millet, Fallow, Coconut |
| Irrigation urgency | CropVision | Low / Medium / High / Critical |
| Rainfall | CHIRPS | season rainfall (mm) |
| NDVI | Sentinel-2 / MODIS | vegetation greenness |
| Surface water | JRC Global Surface Water | seasonal and permanent water (KRS reservoir) |

The images are CropVision's own renderings, copied into `data/mandya/`; they are pixel-aligned with the base map.

## Why it is there

District averages hide geography. The map shows *where* the stress and the fallow are, for instance whether stressed fields sit outside the canal command area, which is what targeting (PMKSY, extension visits) needs.

## Watch out for

Static layers are CropVision's snapshot, not live. Crop labels are from a global product, not field surveys.

## Code

`server/static/mandya.html` → `layerChips()`.
