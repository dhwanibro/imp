# KrishiSetu: bridging data and policy in agriculture

IMP project, Group 19, FLAME University. Faculty advisor: Prof. Mihir Hasabnis.
Team: Ayan Baweja, Dhwani Balchandani, Heetej Jagatia, Mihika Desai, Prisha Basu, Tanishq Halankar.

KrishiSetu answers one question at the start of a sowing season:

> **For this district, which crops should be sown, in which month, and what support would make them work?**

It forecasts a district's weather for the coming months, tests every crop against that weather, ranks the crops that pass, and shows the result in two dashboards:

| Dashboard | Who it is for | What it gives |
|---|---|---|
| **Grower** (`/grow`) | An individual or hobby farmer | Plain-language picks: what to grow, when to sow, when to harvest, why it suits them, what to watch out for. Re-ranked by the grower's own goal (best harvest, save water, nutrition, ease, income). |
| **Policy** (`/policy`) | State agriculture departments, research bodies | Every crop sorted into **recommended / recommended with conditions / discouraged**, the **policy levers** that would unlock the conditional ones (Deliverable 2), an **optimised land plan** (linear programming), weather risk, a sowing calendar, and a model comparison. |

Plus a **Mandya satellite pilot** (`/mandya`): for Mandya district, Karnataka, satellite data from our BAH2026 project (CropVision) replaces guesses with measurements. See [section 10](#10-mandya-satellite-pilot-bah2026).

This README covers everything: how to run it, how it works, every file, every setting, and what is and is not trustworthy yet. For the in-depth "what and why" of every model, see [`KRISHISETU_EXPLAINED.md`](KRISHISETU_EXPLAINED.md); for a line-by-line walkthrough of the original models, see [`TEAM_GUIDE.md`](TEAM_GUIDE.md).

---

## Contents

1. [Quick start](#1-quick-start)
2. [The two dashboards](#2-the-two-dashboards)
3. [How it works, end to end](#3-how-it-works-end-to-end)
4. [The data](#4-the-data)
5. [Weather models](#5-weather-models)
6. [Crop scorers](#6-crop-scorers)
7. [From many forecasts to one answer](#7-from-many-forecasts-to-one-answer)
8. [Policy tiers and policy levers](#8-policy-tiers-and-policy-levers)
   - [8b. Land allocation optimiser](#8b-land-allocation-optimiser)
9. [Grower goals and plain-language advice](#9-grower-goals-and-plain-language-advice)
10. [Mandya satellite pilot (BAH2026)](#10-mandya-satellite-pilot-bah2026)
11. [Command-line use](#11-command-line-use)
12. [API reference](#12-api-reference)
13. [Repository map](#13-repository-map)
14. [Settings you can change](#14-settings-you-can-change)
15. [Testing](#15-testing)
16. [Status: what is real, what is placeholder](#16-status-what-is-real-what-is-placeholder)
17. [Extending it](#17-extending-it)
18. [Troubleshooting](#18-troubleshooting)

---

## 1. Quick start

Requirements: Python 3.10+.

```bash
cd imp
pip install -r requirements.txt

python -m server            # downloads the Kaggle dataset on first run, opens http://127.0.0.1:8000
```

Other ways to start it:

```bash
python -m server --demo              # synthetic test data, no download (shows a "Sample data" banner)
python -m server --csv data.csv      # use a local copy of the dataset
python -m server --msp-file my.xlsx  # a different MSP datasheet
python -m server --port 8080 --no-browser
```

Pages:

- `http://127.0.0.1:8000/`: landing page; choose grower or policymaker
- `http://127.0.0.1:8000/grow`: grower dashboard
- `http://127.0.0.1:8000/policy`: policy dashboard
- `http://127.0.0.1:8000/mandya`: Mandya satellite pilot

If the Kaggle download fails (no internet, no Kaggle access), the server **falls back to synthetic data automatically** and every page shows a yellow banner saying so. Never quote numbers from a page with that banner.

---

## 2. The two dashboards

### 2.1 Grower dashboard (`/grow`)

Four questions, answered by clicking. Results update after every click.

1. **Where is your land?** State and district.
2. **When do you want to start?** One of the next six months.
3. **How much water can you give it?** Rain only / A little / Regular / Plenty. These map to 0, 150, 350 and 700 mm of irrigation per crop season.
4. **What matters most to you?** Best harvest / Save water / Most nutritious / Easiest to grow / Earn more.

What it shows:

- **Your best match**: crop name and common name, sow month, harvest month, duration, a reliability label ("Works in almost every year" / "most years" / "about half of years: a gamble"), a water label ("Light drinker" / "Moderate water" / "Thirsty crop"), up to three reasons it suits the grower and up to two watch-outs.
- **Also good for you**: the next two crops.
- **Your growing calendar**: sow, growing and harvest months for the top three.
- **The season ahead**: typical rainfall and temperature for each month.
- **More options**: every other crop that passes, with a % match to the chosen goal.
- If nothing passes (for example, rain only in the dry season), it says so and suggests what to change.

### 2.2 Policy dashboard (`/policy`)

Controls on the left: state, district, first forecast month, horizon (4 to 12 months), irrigation per season (mm), weather model, crop scorer, number of sampled weather futures, and the minimum feasibility probability needed to recommend a crop.

Panels:

- **Recommendation**: the single best crop and sowing month, with P(feasible), expected score, bad-year score, and MSP margin (if the economic scorer is used).
- **Tier counts**: how many crops are recommended, with conditions, or discouraged.
- **Crop shortlist**: best sowing month per crop, its tier, P(feasible), expected score, how much of its water need rain covers, whether it is grown in the district, MSP margin, and its conditions. Hover a condition for the full text and the policy lever; click a row for the scoring detail.
- **Weather outlook**: monthly rainfall (bars, with a 10th to 90th percentile range) and temperature (line, with band). Backtest accuracy underneath.
- **Sowing calendar**: expected score for every crop x sowing month. Hatched cells are below the feasibility threshold; the outlined cell is the recommendation.
- **Policy levers needed**: which state interventions unlock how many conditional crops. This is the bridge to the advisory brief (Deliverable 2).
- **Land allocation** (income scorer): the optimised split of the district's land across crops under the slider limits, with income and water before/after, the binding constraint and its shadow price (section 8b).
- **Model comparison** (button): every weather model x scorer, which crop each picks, and backtest accuracy.
- **Read before quoting**: caveats generated from the current run (synthetic crop conditions, rainfall unit, whether the ML model beats its baseline, MSP coverage, what is not modelled yet).

---

## 3. How it works, end to end

```
 Kaggle district dataset ──► clean & standardise (krishi/data.py)
          │
          ├──► weather history per (district, year, season)  ──► WEATHER MODEL ──► monthly forecast,
          │                                                       (pick 1 of 3)     1 or 100 sampled futures
          │                                                                                 │
          └──► crop history: yields, where each crop is grown ─────────────┐               │
                                                                           ▼               ▼
   crop ideal conditions (krishi/crops.py) ─────────────────────────► CROP SCORER (pick 1 of 3)
   MSP datasheet (IMP MSP Datasheet.xlsx) ──────────────────────────►  every crop x sowing month:
                                                                        feasible? + score
                                                                               │
                                                                 aggregate across futures
                                                         P(feasible), expected score, bad-year score
                                                                               │
                                             ┌─────────────────────────────────┴─────────────────────┐
                                             ▼                                                       ▼
                               POLICY VIEW (server/app.py)                             GROWER VIEW (server/app.py)
                     three tiers + conditions + policy levers               re-rank by the grower's goal, plain language
```

In words:

1. **Load and clean** the dataset (one row per district, year, season, crop).
2. **Build the district's weather history**: one value per (year, season) for temperature, rainfall, humidity and wind. The state's history is a fallback when the district has too few years.
3. **Forecast** the next months with a weather model. Deterministic models give one future; probabilistic ones give 100.
4. **Score** every crop for every sowing month that fits in the forecast window, in every future. Water and temperature are hard rules (a crop either passes or fails); humidity, wind, local history, yield history, MSP and ML yield only change the score.
5. **Aggregate** across futures: the share of futures in which a crop passes (P(feasible)), its average score counting failures as 0 (expected score), and its 10th-percentile score (bad year).
6. **Present** it: the policy view adds tiers and policy levers; the grower view re-ranks by the grower's goal and translates everything into plain language.

---

## 4. The data

| Source | File | Used for |
|---|---|---|
| Kaggle `vihith12/crop-yield-prediction-dataset` | downloaded by `kagglehub` | Weather history, crop yields, where each crop is grown, soil and N/P/K (ML scorer) |
| MSP datasheet | `IMP MSP Datasheet.xlsx` | Announced MSP and projected C2 cost per crop (economic scorer, "Earn more" goal) |
| Crop ideal conditions | `krishi/crops.py` | Water need, temperature and humidity ranges, wind limit, season length for 18 crops. **Placeholder values.** |
| Crop profiles | `CROP_PROFILE` in `server/app.py` | Common names, crop group (for icons) and an indicative nutrition score. **Placeholder values.** |

Dataset columns used: `state_names`, `district_names`, `crop_year`, `season_names`, `crop_names`, `area`, `production`, `temperature`, `precipitation`, `humidity`, `wind_speed`, `soil_type`, `N`, `P`, `K`.

Two limits of the dataset shape the whole design:

- **It has seasons, not months.** `SEASON_MONTHS` in `krishi/config.py` maps seasons onto months (Kharif = Jun to Oct, Rabi = Nov to Mar, and so on). A month's value is the average of the seasons that cover it, so neighbouring months often show identical weather.
- **Its rainfall unit is undocumented.** The loader guesses: median below 25 means mm per day, otherwise mm per season. The guess is printed on every CLI run and shown on the dashboard. A wrong guess changes the water rule, so check it (`--precip-unit` overrides it on the CLI).

Cleaning: trims and lowercases text, converts Kelvin to Celsius if temperatures are above 100, drops rows missing year, temperature or rainfall.

The 18 crops modelled: Rice, Wheat, Maize, Bajra, Jowar, Ragi, Gram, Tur, Moong, Urad, Groundnut, Soyabean, Sunflower, Cotton, Mustard, Potato, Onion, Sesamum. Sugarcane and other crops longer than the forecast horizon are excluded.

---

## 5. Weather models

All three fit a straight-line trend per (season, variable) on the last 15 years, then turn seasonal values into monthly ones. They differ in how they treat year-to-year variation.

| Model | Output | Idea | Main weakness |
|---|---|---|---|
| `linear_trend` (baseline) | 1 future | The trend line, clipped to values ever observed | Claims certainty; cannot express a dry year |
| `ar_trend` | 100 futures | Trend plus AR(1) deviations: a wet year slightly raises the odds of another | Each variable simulated independently |
| `bootstrap` | 100 futures | Trend plus the whole set of deviations from a randomly chosen real past year | Can only repeat years it has seen |

`bootstrap` keeps real relationships (a dry Kharif tends to be a hot Kharif), which is why the grower dashboard uses it.

**Backtest.** Every run refits the model without the last 3 years and predicts them. Reported: `temp_MAE`, `precip_MAE` (average error; lower is better) and, for probabilistic models, `temp_cov80` and `precip_cov80` (share of real values inside the 10 to 90% band; should be near 0.80). Needs at least 9 years of history.

None of these is a real weather forecast; they describe the typical climate of the coming months and how much it varies.

---

## 6. Crop scorers

Every scorer returns, for each crop and sowing month: `feasible` (yes/no) and `score` (higher is better).

| Scorer | Water model | Economics | Use it for |
|---|---|---|---|
| `rule_based` | flat rule: 0.8 x rain + irrigation vs a fixed need | none | baseline, explaining the method |
| `ml_yield` | flat rule | none | testing whether an ML yield model adds skill |
| `economic` | flat rule | MSP vs C2 per quintal | the earlier economic stage |
| **`fao56`** | **FAO-56 monthly water balance, FAO-33 yield response** | none | water realism without prices |
| **`income`** (dashboard default) | **FAO-56** | **income per hectare at MSP, with a bad-year figure** | the recommendations and the land optimiser |

The first three are kept unchanged so earlier results stay reproducible; compare them with `--compare` or the dashboard's "Compare models".

### 6.1 `rule_based` (baseline)

Over the crop's growing window:

| Factor | Rule | Hard or soft |
|---|---|---|
| Water | `supply = 0.8 x window rain + irrigation`; passes if `supply / need >= 0.85` | **Hard** |
| Temperature | 1 inside the ideal range, falling to 0 at the absolute limits; must average >= 0.4 | **Hard** |
| Humidity | multiplies the score by 0.5 to 1 | Soft |
| Wind | penalty if mean wind exceeds the crop's limit | Soft |
| Local history | 1.0 if grown in the district that season, 0.85 if only in the state, 0.5 if neither | Soft |
| Yield prior | district yield vs national yield for the crop, 0 to 1 | Soft (30% weight) |

```
score    = temperature x water x humidity x wind x local_history x (0.7 + 0.3 x yield_prior)
feasible = water rule passed AND temperature >= 0.4
```

### 6.2 `ml_yield`

Same rules, plus a gradient-boosting model (`HistGradientBoostingRegressor`) trained on the dataset to predict relative yield (yield divided by the crop's national average) from weather, soil and N/P/K. It only re-ranks; it never changes feasibility.

**Check before trusting it:** each run reports `holdout_mae` against `baseline_mae` (always predicting the average) on the last 3 years. If `holdout_mae` is not clearly lower, the model has no skill. The policy dashboard prints this check automatically.

### 6.3 `economic` (MSP stage)

Same rules, plus a preference for crops whose MSP sits well above their full cost of cultivation:

```
margin_c2  = announced MSP / projected C2 cost - 1
econ_score = clip(margin_c2 / 0.30, 0, 1)          # 30% above cost or more = full marks
score      = rule_based_score x (0.6 + 0.4 x econ_score)
```

C2 is used instead of A2+FL because MSP is set at about 150% of A2+FL for almost every crop, so that ratio does not separate crops. The datasheet currently holds **kharif crops only**: Wheat, Gram, Mustard, Potato and Onion have no MSP and get the median score of priced crops (no bonus, no penalty). Adding rabi rows to the sheet fixes this with no code change. Variety rows (Paddy Common/Grade A, etc.) are collapsed to the base variety.

### 6.4 `fao56` (FAO-56 water balance)

Replaces the flat water rule with the standard FAO method, month by month over the growing window (`krishi/scoring/fao56.py`, parameters in `krishi/agronomy.py`):

| Step | Formula | Source |
|---|---|---|
| Reference ET | ET0 = p (0.46 T + 8) mm/day (Blaney-Criddle), p from latitude and month; **measured ET0 in pilot districts** | FAO-24 |
| Crop demand | ETc = Kc x ET0 x days, Kc following the four growth stages (initial, development, mid, late) | FAO-56 Tables 11, 12 |
| Rice | + 3 mm/day percolation (puddled fields) | common practice, assumption |
| Effective rain | Peff = P (125 - 0.2 P) / 125 for P <= 250 mm/month, else 125 + 0.1 P | USDA-SCS (as in CROPWAT) |
| Soil carry-over | a 100 mm bucket carries surplus rain to the next month, starting half full | simplification |
| Irrigation | applied to cover any shortfall until the season's irrigation budget (slider) is used up | |
| Yield response | relative yield = 1 - Ky (1 - ETa / ETc) | FAO-33 Table 24 |

Rules: water passes if the crop gets at least 75% of its demand; temperature as before. `score = temperature x relative yield x humidity x wind x local history x yield prior`.

New columns: `etc_mm` (water need), `peff_mm`, `irr_mm` (irrigation actually needed), `eta_ratio`, `rel_yield`, `ky`, `et0_source` (`satellite`, `mixed` or `blaney-criddle`).

**Sourcing.** Kc values and stage lengths are from FAO-56; Ky from FAO-33. Each crop carries a flag in `agronomy.py`: `fao` (taken directly), `proxy` (FAO has no entry, nearest listed crop used: pigeon pea uses dry bean, ragi and bajra use millet, moong and urad use green gram) or `assumed` (no FAO-33 Ky: rice 1.1, mustard 1.0, sesame 1.0). Stage lengths are FAO examples, some scaled to Indian durations; check them for your region. **Temperature ranges are still the old unsourced placeholders.**

**Blaney-Criddle** uses mean temperature only and is rough (about +/-20-25%). State centroid latitudes are used (`STATE_LAT`). In pilot districts it is replaced by measured ET0 (section 10).

### 6.5 `income` (income per hectare)

Builds on `fao56` (`krishi/scoring/income.py`):

```
Y_norm      normal yield, q/ha: district history (last 10 years), else state, else national
            (production / area, assumed tonnes and hectares, x 10)
income      = MSP x Y_norm x relative_yield  -  C2 x Y_norm          (Rs/ha, net over full cost)
margin_adj  = (MSP / C2) x relative_yield - 1
score       = fao56_score x (0.6 + 0.4 x clip(margin_adj / 0.30, 0, 1))
```

Water stress cuts the harvest but not the cost, so a dry year can make a crop loss-making. Aggregated over weather futures this gives an expected income (`income_rs_ha`) and a bad-year income (`income_p10`, 10th percentile). Crops without an MSP or without any yield record get no income figure and a neutral economic score.

Limits: C2 per quintal is CACP's all-India figure; MSP is a floor price that is only procured at scale for some crops.

---

## 7. From many forecasts to one answer

For each (crop, sowing month), across all sampled futures (`krishi/scoring/aggregate.py`):

| Quantity | Meaning |
|---|---|
| `p_feasible` | Share of futures where water and temperature rules pass |
| `p_water_ok` | Same, for the water rule alone |
| `exp_score` | Average score, counting failing futures as 0. **The main ranking value.** |
| `score_p10` | 10th percentile score: the "bad year" outcome |

The recommendation is the highest `exp_score` among options with `p_feasible >= min_prob` (default 0.5). If nothing clears the threshold, the best option overall is shown and flagged.

---

## 8. Policy tiers and policy levers

The model outputs scores and probabilities. The three tiers from the proposal are assigned in `server/app.py` (`classify()`), using thresholds in `TIER_RULES`:

| Tier | Rule |
|---|---|
| **Discouraged** | P(feasible) below the slider threshold, or expected score below 0.20 |
| **Recommended** | P(feasible) >= 0.80, expected score >= 0.50, and no conditions |
| **Recommended with conditions** | Everything else |

Each condition points to a policy lever (`LEVERS`):

| Condition | Raised when | Policy lever |
|---|---|---|
| Weather risk | P(feasible) < 0.80 | Crop insurance (PMFBY) and a contingency seed plan |
| Needs irrigation | effective rain covers < 85% of water need | Assured irrigation / micro-irrigation; check block groundwater stress |
| Not grown locally | crop not recorded in the district | Extension support: demo plots, training, certified seed |
| Marginal temperature | temperature score < 0.70 | Heat/cold-tolerant varieties or shifted sowing date |
| No MSP | economic scorer, crop has no MSP | Procurement centre or price support / market linkage |
| Thin MSP margin | MSP over C2 cost < 10% | Input-cost support or credit at sowing |
| Moderate score | no other condition, but expected score < 0.50 | Agronomic review before promoting |
| Yield loss from water stress | FAO-56 scorers: relative yield < 85% | Protective irrigation at critical stages, or a shorter-duration variety |
| Loss-making at MSP | income scorer: negative income per hectare | Price support / procurement, or input-cost support |
| Measured water stress | pilot district: satellite moisture stress >= 0.6 in the crop's months | PMKSY micro-irrigation, prioritised in high-urgency command areas |

With the FAO-56 scorers, "Needs irrigation" uses effective rain / crop water demand.

The "Policy levers needed" panel counts, for each lever, how many conditional crops it would unlock. **These thresholds and mappings are team judgement calls, not model outputs.** Change them in `TIER_RULES` and `LEVERS`.

---

## 8b. Land allocation optimiser

`krishi/allocate.py`; shown as **Land allocation** on the policy page and as the optimised plan on the Mandya page. This is the proposal's applied-maths step: a linear programme (scipy, HiGHS solver) that chooses hectares per crop.

```
maximise    sum_c  v_c x_c,     v_c = (1 - risk) x expected income + risk x bad-year income   (Rs/ha)
subject to  sum_c x_c                <= free land      (today's area of these crops + usable fallow)
            sum_c irr_c x_c          <= (1 + water change) x today's irrigation use
            (1 - max drop) x today_c <= x_c <= today_c + max gain x total land
            pulses                   >= pulse minimum x total land
```

- **Inputs** come from the `income` scorer: for each crop, the sowing month with the best risk-adjusted income among options feasible in at least `min_prob` of futures, its income and its irrigation need (FAO-56).
- **Today's land** comes from the district dataset (latest year, the season of the first forecast month) or, in a pilot district, the satellite crop map plus usable fallow.
- **Held crops**: crops with no MSP, no yield record, or no feasible sowing month stay at today's area (and their water still counts). Crops KrishiSetu does not model (sugarcane, coconut in Mandya) are shown separately with their FAO-56 irrigation demand.
- **Water rule**: by default the plan may not use more irrigation water than today (sustainability; cf. NITI Aayog's Composite Water Management Index). If even the minimum areas cannot meet the cap, it is relaxed and the page says so.
- **Shadow prices** report what one more hectare of land, or 1,000 m3 more irrigation water, would add to income, which shows the constraint actually holding the district back.

| Slider (policy page) | Default | Meaning |
|---|---|---|
| Max gain per crop | 10% | most land a crop can gain, as a share of total land (stands in for the price-arrival ceiling) |
| Max drop per crop | 50% | most a crop can lose, as a share of its own area |
| Irrigation water vs today | 0% | allowed change in total irrigation water |
| Min pulses share | 0% | nutrition / import-substitution floor |
| Weight on bad year | 30% | risk aversion |
| Usable fallow | 50% | pilot districts only |

Limits: linear, so prices do not fall as supply rises (the max-gain bound stands in for that until mandi arrivals data is added); one season at a time; MSP prices; income figures inherit the income scorer's limits.

---

## 9. Grower goals and plain-language advice

`POST /api/grow` always uses the `bootstrap` weather model with 100 futures, an 8-month horizon, and the `income` scorer when the MSP sheet exists (otherwise `fao56`). It keeps crops with P(feasible) >= 0.5, takes each crop's best sowing month, and re-ranks:

```
match = expected_score / best_expected_score                              (goal = Best harvest)
match = 0.5 x expected_score / best_expected_score + 0.5 x goal_fit        (any other goal)
```

| Goal | `goal_fit` |
|---|---|
| Save water | 1 for the least thirsty passing crop, 0 for the thirstiest |
| Most nutritious | the crop's nutrition score in `CROP_PROFILE` (fibre crops are dropped) |
| Easiest to grow | average of: grown locally (1 / 0.6 / 0.2), short season (3 months = 1), P(feasible) |
| Earn more | income per hectare relative to the best passing crop; no income figure = 0.3 |

Labels shown to the grower:

| Label | Rule |
|---|---|
| Works in almost every year / most years / about half of years | P(feasible) >= 0.9 / >= 0.7 / otherwise |
| Light drinker / Moderate water / Thirsty crop | FAO-56 water need < 400 / < 700 / otherwise (mm per season) |
| "~N mm watering", "~Rs X/ha profit" | FAO-56 irrigation need; income per hectare at MSP after full cost |
| "Why it suits you" | grown in the district, temperature score >= 0.9, P(feasible) >= 0.9, low water need, nutrition note, MSP margin |
| "Watch out for" | translated from the policy conditions (needs watering, not common locally, temperature on the edge, weather risk, no MSP) |

**Nutrition scores are indicative placeholders**, written to reflect broad food-group facts (pulses and millets high, staple cereals lower, cotton zero). Replace them with values from NIN's *Indian Food Composition Tables* (IFCT 2017) before presenting them as findings.

---

## 10. Mandya satellite pilot (BAH2026)

### What BAH2026 is

`Developer/BAH2026` is a separate project, **CropVision**: satellite crop-type mapping and irrigation advisory for **Mandya district, Karnataka**. It builds a 30-band feature cube on Google Earth Engine (Sentinel-2, Sentinel-1, Landsat 8/9, MODIS, CHIRPS rainfall, ERA5-Land weather, ESA WorldCover, JRC surface water, ESA WorldCereal) at 250 m (437 x 375 cells of 6.25 ha). From it, it produces:

- a **crop-type map** (Paddy, Sugarcane, Maize, Ragi/Millet, Fallow, Coconut; labels from ESA WorldCereal, plus a Random Forest at about 69% held-out accuracy);
- a **FAO-56 water balance every 8 days** for Rabi 2024-25 (Dec to May): crop water demand (ETc), rain, moisture stress (0 = wet, 1 = dry), irrigation urgency and recommended irrigation;
- a mapping to national programmes (PMKSY, PMFBY, NMSA, DAM).

It describes what **is** growing and how dry it is. KrishiSetu recommends what **should** be grown. The pilot joins the two for Mandya.

### How Mandya's satellite data enters the model

No new satellite download is needed: everything below uses the compact import in `data/mandya/`.

| Part of KrishiSetu | Ordinary district | Mandya |
|---|---|---|
| Reference ET (FAO-56 balance) | Blaney-Criddle estimate from temperature | **Measured ET0** (ERA5-Land, FAO-56 Penman-Monteith) for Dec to May, the same method CropVision uses; estimate for other months (`et0_source` says which) |
| Rain | weather model (100 futures) | weather model (100 futures), so results reflect many possible years rather than only 2024-25 |
| "Grown here" | dataset says yes/no | satellite-mapped crops (Ragi, Rice, Maize) count as grown, with hectares |
| Land optimiser baseline | dataset areas, latest year | **satellite crop map** + a share of the 41,456 ha fallow (slider) |
| Other crops | not shown | sugarcane and coconut held fixed, with FAO-56 irrigation demand from satellite ET0 |
| Evidence condition | none | **Measured water stress** when satellite moisture stress in the crop's months is >= 0.6 |
| Older scorers (no water balance) | none | score multiplied by `1 - 0.5 x stress x min(1, water need / 800 mm)` instead |
| Findings | none | fallow share and which low-water crops could use it; sugarcane's share and its irrigation demand, and what freeing 10% of it would irrigate; the anchor crop; the driest month |

Where you see it:

- `/mandya`: KPIs, a layer map (crop type, moisture stress, irrigation urgency, rainfall, NDVI, land cover, surface water), land use, monthly rain against crop demand, 8-day stress, KrishiSetu's Mandya recommendations (water need, irrigation, yield, income, whether ET0 was measured), the optimised land plan, a **check of KrishiSetu's estimates against the satellite** (rain against the model's 10-90% range; Blaney-Criddle ET0 against measured), and programme alignment.
- `/policy` with Mandya selected: a green "Satellite pilot active" panel with the findings, satellite areas under "Grown here", and the land optimiser starting from the satellite map.
- `/grow` with Mandya selected: a "Uses satellite data" tag, satellite area in "Why it suits you", and a satellite water warning in "Watch out for".

### Importing or refreshing the data

The pilot reads a compact copy, not BAH2026 directly:

```bash
python tools/import_bah2026.py ../BAH2026/crop_advisory_ai
```

This reads `maps/stats.json`, `maps/base_map.png` and `maps/layers/*.png` from CropVision and writes `data/mandya/pilot.json` plus 10 map layers (under 1 MB). Re-run it whenever CropVision regenerates its maps. It does not need Earth Engine.

### Limits, stated plainly

- **One season.** Satellite data covers Rabi 2024-25, Dec to May, and is used as "what these months look like" in Mandya for any year. Windows in Jun to Nov get no adjustment (shown as "no data" or as a partial share of the window).
- **Mandya must be in the district dataset** for recommendations. If it is not, `/mandya` still shows the satellite maps and water balance, and says so.
- **Crop labels** come from ESA WorldCereal, not field surveys. Pulses and oilseeds are not mapped, so "not mapped" does not mean "not grown".
- **The land budget numbers (10%, half of fallow) are placeholders** for the proposal's price-arrival ceiling, which needs mandi arrivals data.
- **Data quality:** CropVision's own deficit figure sometimes exceeds crop demand (for example May 2025), so KrishiSetu uses stress, rain and ETc instead.
- **Not imported yet:** the newer Kharif 2025 CropVision run (`BAH2026/ui_latest`, Mandya and Mysuru command area). Its data lives on Google Drive (`BAH2026_GEE/processed`), not on this machine. The raw 30-band cube (`exports/mandya/`) is also not on this machine; the pilot does not need it.

---

## 11. Command-line use

The model runs without the dashboard too:

```bash
python crop_reco.py                                          # baseline, busiest district
python crop_reco.py --state maharashtra --district pune --start 2026-10
python crop_reco.py --weather-model bootstrap --scorer economic
python crop_reco.py --compare                                # all weather models x all scorers
python crop_reco.py --weather-model bootstrap --scorer income    # FAO-56 + income per hectare
python crop_reco.py --list-models
python tests/test_smoke.py                                   # fast sanity check on fake data
```

| Flag | Default | Meaning |
|---|---|---|
| `--state`, `--district` | busiest district | Region (case-insensitive) |
| `--start` | next month | First forecast month, `YYYY-MM` |
| `--horizon` | 8 | Months to forecast |
| `--irrigation` | 350 | Irrigation available per crop season, mm |
| `--precip-unit` | auto | `mm_day`, `mm_month` or `mm_season` |
| `--msp-file`, `--msp-year` | the sheet in `imp/`, latest year | MSP data for the economic scorer |
| `--weather-model` | `linear_trend` | `linear_trend`, `ar_trend`, `bootstrap` |
| `--scorer` | `rule_based` | `rule_based`, `ml_yield`, `economic` |
| `--samples` | 100 | Futures for probabilistic models |
| `--min-prob` | 0.5 | Feasibility needed to recommend |
| `--seed` | 0 | Reproducible sampling |
| `--compare` | off | Run every combination |

CLI outputs go to `output/`: `weather_forecast.csv`, `crop_conditions.csv`, `crop_recommendations.csv`, `model_comparison.csv`.

---

## 12. API reference

All endpoints are served by `python -m server`. Responses are JSON.

| Method | Path | Body / purpose |
|---|---|---|
| GET | `/api/meta` | Data source, demo flag, regions (state to districts), model and scorer names, defaults, tier rules, levers |
| POST | `/api/run` | Policy run. Body: `state, district, start, horizon, irrigation, precip_unit, msp_year, weather_model` (default `bootstrap`), `scorer` (default `income`), `samples, min_prob, seed`, and optimiser settings `max_gain, max_drop, water_change, pulse_min, risk, fallow_usable`. Returns region, forecast, backtest, ML metrics, MSP summary, best option, best per month, every option with tier and conditions, shortlist, crop conditions, `allocation` (the optimised land plan, income scorer only), `water_model`, and `pilot` (findings) for pilot districts |
| POST | `/api/compare` | Same body; returns one row per weather model x scorer |
| GET | `/api/grow/meta` | Goals, water levels, crop profiles |
| POST | `/api/grow` | Grower run. Body: `state, district, start, water (rain/some/regular/plenty), goal (harvest/water/nutrition/easy/earn)`. Returns ranked picks with plain-language reasons, and the forecast |
| GET | `/api/pilot?state=karnataka&district=mandya` | Satellite pilot summary: source, land use, monthly and 8-day water balance, layers, programmes, fixed-crop water, model-vs-satellite check, whether the district is in the dataset |
| GET | `/pilot-data/mandya/...` | Pilot map images |
| GET | `/`, `/grow`, `/policy`, `/mandya` | The pages |

Example:

```bash
curl -X POST localhost:8000/api/grow -H 'content-type: application/json' \
     -d '{"state":"karnataka","district":"mandya","water":"some","goal":"water"}'
```

Interactive API docs: `http://127.0.0.1:8000/docs`.

The server loads the dataset once and caches each region's prepared data and fitted scorers, so only the first run per district (and per scorer) is slow.

---

## 13. Repository map

```
imp/
  README.md                 this file
  TEAM_GUIDE.md             detailed model guide (weather models, scorers, maths, FAQ)
  CODE_WALKTHROUGH.md       line-by-line notes on the original single script
  requirements.txt          pandas, numpy, scikit-learn, openpyxl, kagglehub, fastapi, uvicorn
  crop_reco.py              CLI entry point
  IMP MSP Datasheet.xlsx    MSP and cost of cultivation (kharif, by year)

  krishi/                   the model package
    config.py               season-to-month maps, variable names, paths
    data.py                 load and clean the dataset; rainfall-unit guess; region choice
    units.py                rainfall unit conversion
    crops.py                ideal crop conditions (placeholder), crop-name matching, yield priors
    msp.py                  loads the MSP sheet, maps it to model crops
    registry.py             plug-in registries for weather models and scorers
    pipeline.py             builds weather and scoring contexts; forecast bands
    agronomy.py             FAO-56 Kc / stages, FAO-33 Ky (with source flags), Blaney-Criddle ET0, SCS effective rain
    allocate.py             land allocation optimiser (linear programme, shadow prices)
    pilot.py                satellite pilot districts (Mandya): measured ET0, land baseline, fixed-crop water, findings
    cli.py                  command line (single run and --compare)
    weather/
      forecaster.py         shared machinery: trends, monthly assembly, sampling, backtest
      linear_trend.py       weather model 1 (baseline)
      ar_trend.py           weather model 2
      bootstrap.py          weather model 3
    scoring/
      scorer.py             scorer interface
      rule_based.py         scorer 1 (baseline)
      ml_yield.py           scorer 2
      economic.py           scorer 3 (MSP per quintal)
      fao56.py              scorer 4 (FAO-56 water balance + FAO-33 yield response)
      income.py             scorer 5 (income per hectare at MSP)
      aggregate.py          probabilities and risk-aware ranking

  server/                   the dashboards
    __main__.py             `python -m server`: loads data, starts uvicorn, opens the browser
    app.py                  FastAPI API: policy run, compare, grower run, tiers, levers, crop profiles
    static/
      krishi.css            shared design system (colours, type, nav)
      index.html            landing page
      grow.html             grower dashboard
      policy.html           policy dashboard
      mandya.html           Mandya satellite pilot

  data/mandya/              pilot.json + map layers imported from BAH2026 (tools/import_bah2026.py)
  tools/import_bah2026.py   copies CropVision's Mandya outputs into data/mandya/

  tests/
    mock_data.py            synthetic dataset with the real schema (also used by --demo)
    test_smoke.py           smoke tests
  legacy/crop_reco_v1.py    original single-script baseline, kept as a test oracle
  output/                   CSVs written by the CLI
  read_tif.py, viz_tif.py   helpers for the rabi 8-day satellite tile (rabi_2023_24_8day_*.tif)
```

The web layer does not change any model logic. Model-side changes are: an optional `df=` argument on `pipeline.prepare()` so the server can load the dataset once; `krishi/pilot.py`, which adjusts aggregated results for pilot districts only; and an optional `regions=` argument on `tests/mock_data.make_mock()` (the demo adds Mandya).

---

## 14. Settings you can change

| What | Where |
|---|---|
| Season-to-month mapping, sowing months | `SEASON_MONTHS`, `SEASON_SOW` in `krishi/config.py` |
| Crop water need, temperature ranges, season length | `_BASE_CROPS` in `krishi/crops.py` |
| Water/temperature thresholds, effective-rain share, yield weight | class constants in `krishi/scoring/rule_based.py` |
| MSP weight and 30% cap | class constants in `krishi/scoring/economic.py` |
| Tier thresholds | `TIER_RULES` in `server/app.py` |
| Condition to policy-lever mapping | `LEVERS` in `server/app.py` |
| Grower water levels (mm) | `WATER_LEVELS` in `server/app.py` |
| Grower goals, nutrition scores, common names | `GOALS`, `CROP_PROFILE` in `server/app.py` |
| FAO-56 crop parameters (Kc, stages, Ky), latitudes | `FAO`, `STATE_LAT`, `DISTRICT_LAT` in `krishi/agronomy.py` |
| FAO-56 water pass threshold, soil bucket | `ETA_OK`, `TAW_MM` in `krishi/scoring/fao56.py` |
| Income weight and margin cap | `ECON_WEIGHT`, `FULL_MARGIN` in `krishi/scoring/income.py` |
| Optimiser defaults | `AllocParams` in `krishi/allocate.py` (or the sliders) |
| Satellite stress weight (older scorers), stress flag | `STRESS_WEIGHT`, `THIRST_REF_MM`, `STRESS_FLAG` in `krishi/pilot.py` |
| Land budget (cap per crop, usable fallow) | `LAND_CAP_SHARE`, `FALLOW_USABLE` in `krishi/pilot.py` |
| Add another pilot district | `PILOTS` in `krishi/pilot.py` + a `data/<district>/pilot.json` |
| Colours, fonts | `server/static/krishi.css` |

---

## 15. Testing

```bash
python tests/test_smoke.py
```

Checks that every weather model x scorer runs, forecasts have the right shape and physical ranges, the baseline matches the original script, backtests run, the MSP loader maps crops correctly, the economic scorer only re-ranks, a new model can be plugged in, the FAO-56 balance behaves physically (Kc follows the stages, ET0 is plausible, more irrigation never lowers yield), the income scorer and optimiser respect land and water limits and never do worse than today's mix, and Mandya's measured ET0 replaces the estimate.

To check the dashboards without the real data: `python -m server --demo`.

---

## 16. Status: what is real, what is placeholder

**Working and tested (on synthetic data):** the full pipeline, all 3 x 3 model combinations, the API, both dashboards, the tier and lever logic, the goal re-ranking.

**Not yet verified:**

- **The real Kaggle dataset has not been run through the dashboard.** Run `python -m server`, then check the rainfall-unit guess and that districts look sensible.
- **Water parameters are now sourced** (FAO-56 / FAO-33) for the `fao56` and `income` scorers, with proxy/assumed values flagged. **Temperature and humidity ranges are still synthetic**; sourcing them from FAO EcoCrop is the next most valuable improvement. The older scorers still use the fully synthetic table.
- **Blaney-Criddle ET0** is rough (about +/-20-25%) outside pilot districts.
- **Income** assumes the dataset records tonnes and hectares, and uses CACP's all-India C2 per quintal.
- **Nutrition scores are indicative.** Replace with NIN IFCT 2017 values.
- **`ml_yield` has no demonstrated skill** until its held-out MAE beats the baseline on real data.
- **MSP covers kharif crops only.**
- **Weather models are climatology, not forecasts.** The dataset has seasons, not months.
- **Not modelled yet** (described in the proposal): price falling as more land shifts to a crop (the optimiser's max-gain limit stands in for it), block-level groundwater availability, and the backtest of recommendations against what farmers actually planted.
- **Tier thresholds and lever mappings** are team judgement calls.
- **Mandya pilot:** one season of satellite data (Rabi 2024-25); the newer Kharif 2025 run is on Google Drive and not imported (section 10).

---

## 17. Extending it

- **New weather model**: one class with `fit(ctx)` and `predict_season(season, var, year)` (plus `simulate()` if probabilistic), decorated with `@WEATHER_MODELS.register("name")`, imported in `krishi/weather/__init__.py`. It appears in the CLI and both dashboards automatically. See TEAM_GUIDE section 9.
- **New scorer**: implement `fit(ctx)` and `evaluate(forecast)`, register with `@SCORERS.register("name")`, import in `krishi/scoring/__init__.py`. Build on `RuleBasedScorer` to keep the hard rules.
- **Real crop conditions**: return a DataFrame with the same columns as `generate_crop_conditions()` and use it in `pipeline.prepare()`.
- **New grower goal**: add it to `GOALS`, add a branch in `goal_factor()` in `server/app.py`, and add a button in `GOALS` in `server/static/grow.html`.
- **New policy condition**: add a check in `classify()` and an entry in `LEVERS`; add a short label to `SHORT` in `policy.html`.

---

## 18. Troubleshooting

| Problem | Fix |
|---|---|
| Yellow "Sample data" banner | Kaggle download failed. Check internet and Kaggle credentials, or pass `--csv` |
| Nothing is feasible | Too little water for the season: raise irrigation, choose a start nearer the monsoon, or check the rainfall-unit guess |
| District not found | Names follow the dataset's spelling; pick from the dropdown |
| "economic scorer needs the MSP datasheet" | Keep `IMP MSP Datasheet.xlsx` in `imp/`, or pass `--msp-file` |
| First run of a district is slow | Normal: data is prepared and models fitted once, then cached |
| `ml_yield` is slow | It trains a model on the first run per district |
| Port in use | `python -m server --port 8080` |
| Fonts look plain | Fraunces/Inter load from Google Fonts; offline, the page falls back to system fonts |
