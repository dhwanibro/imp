# Method and limits (Mandya pilot page, bottom)

## What it says, and why each point matters

| Point | Why it matters |
|---|---|
| **One season** (Rabi 2024-25, Dec–May), used as "what these months look like" | One year can be unusual; windows in Jun–Nov get no satellite adjustment. |
| **How the satellite data enters the model**: measured ET0 replaces the estimate in the FAO-56 balance; rain stays modelled | ET0 varies little from year to year, so one season is a sound stand-in; rain varies a lot, so one season is not. |
| **Land**: the satellite map is the optimiser's starting point; sugarcane and coconut held, with their water computed | The baseline is measured, not recorded statistics. |
| **Older scorers** use a stress penalty instead | They have no water balance; FAO-56 scorers do not get the penalty (no double counting). |
| **Crop labels** come from ESA WorldCereal 2021 | Not field surveys; pulses and oilseeds are not mapped. |
| **Data quality**: CropVision's deficit sometimes exceeds demand | KrishiSetu uses stress, rain and ET0 instead. |
| **Sources**: Sentinel-2, Sentinel-1, Landsat 8/9, MODIS, CHIRPS, ERA5-Land, FAO-56, ESA WorldCover, JRC GSW, ESA WorldCereal | Every number on the page traces to an open dataset. |

## Not yet included

The newer Kharif 2025 CropVision run (Mandya and Mysuru) lives on Google Drive and is not imported. Re-run `python tools/import_bah2026.py` after any CropVision update.

## Code

`server/static/mandya.html`; `krishi/pilot.py`; `tools/import_bah2026.py`.
