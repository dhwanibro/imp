# Dashboard feature descriptions

One file per feature of the KrishiSetu dashboards: what it shows, how to read it, how every number is calculated, why it exists, what changes it, and what to be careful about.

For the models behind all of this, see [`../KRISHISETU_EXPLAINED.md`](../KRISHISETU_EXPLAINED.md). For running the app, see [`../README.md`](../README.md).

Start the app with `python -m server` (or `python -m server --demo` for sample data) and open `http://127.0.0.1:8000`.

## Pages and features

### 1. Landing page (`/`)
- [01 Landing page](1_landing/01_landing_page.md)

### 2. Grower dashboard (`/grow`), for individual and hobby growers
- [01 The four questions](2_grower/01_the_four_questions.md)
- [02 Your best match](2_grower/02_your_best_match.md)
- [03 Also good for you](2_grower/03_also_good_for_you.md)
- [04 Your growing calendar](2_grower/04_your_growing_calendar.md)
- [05 The season ahead](2_grower/05_the_season_ahead.md)
- [06 More options](2_grower/06_more_options.md)
- [07 When nothing fits](2_grower/07_when_nothing_fits.md)
- [08 Banners and tags](2_grower/08_banners_and_tags.md)

### 3. Policy dashboard (`/policy`), for state departments and research bodies
- [01 Scenario controls](3_policy/01_scenario_controls.md)
- [02 Model controls](3_policy/02_model_controls.md)
- [03 Recommendation card](3_policy/03_recommendation_card.md)
- [04 Tier counts](3_policy/04_tier_counts.md)
- [05 Satellite pilot panel](3_policy/05_satellite_pilot_panel.md)
- [06 Crop shortlist](3_policy/06_crop_shortlist.md)
- [07 Weather outlook](3_policy/07_weather_outlook.md)
- [08 Sowing calendar](3_policy/08_sowing_calendar.md)
- [09 Policy levers needed](3_policy/09_policy_levers_needed.md)
- [10 Land allocation](3_policy/10_land_allocation.md) (the optimiser, in depth)
- [11 Model comparison](3_policy/11_model_comparison.md)
- [12 Read before quoting](3_policy/12_read_before_quoting.md)

### 4. Mandya satellite pilot (`/mandya`)
- [01 Headline numbers](4_mandya/01_headline_numbers.md)
- [02 The district from above (map)](4_mandya/02_the_district_from_above.md)
- [03 What is growing](4_mandya/03_what_is_growing.md)
- [04 Water through the season](4_mandya/04_water_through_the_season.md)
- [05 What this changes in KrishiSetu](4_mandya/05_what_this_changes.md)
- [06 Optimised land plan](4_mandya/06_optimised_land_plan.md)
- [07 Estimates vs satellite](4_mandya/07_estimates_vs_satellite.md)
- [08 Where this fits nationally](4_mandya/08_where_this_fits_nationally.md)
- [09 Method and limits](4_mandya/09_method_and_limits.md)

## Words used everywhere

| Term | Meaning |
|---|---|
| Future | One of the 100 simulated versions of the coming season produced by the weather model |
| P(feasible) | Share of futures in which a crop passes both hard rules (enough water, tolerable temperature) |
| Expected score | Average suitability score across futures, counting failed futures as 0. The main ranking value (0 to 1). |
| Bad year | The 10th-percentile outcome across futures |
| Water need (ETc) | Water the crop uses over its season, FAO-56 (crop coefficient × reference evapotranspiration) |
| Irrigation | Watering needed on top of the rain the crop can use |
| Yield (relative) | Harvest as a share of what it would be with no water shortage (FAO-33) |
| Income /ha | Net income per hectare at MSP after full cost (C2) |
| Tier | Recommended / With conditions / Discouraged |
| Condition | A specific barrier (needs irrigation, not grown locally, …) linked to a policy lever |

## Every page shows sample-data warnings

If the real Kaggle dataset could not be loaded, every page shows a yellow banner ("Demo data" / "Sample data"). **Never quote numbers from a page with that banner.**
