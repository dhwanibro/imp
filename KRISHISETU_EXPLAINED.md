# KrishiSetu, explained end to end

What every part of the system does, how it does it, and **why it was built that way**.

IMP Group 19, FLAME University · Faculty advisor: Prof. Mihir Hasabnis

This document is the "why" companion to the code. For how to run things, see `README.md`; for a line-by-line walkthrough of the original weather and rule-based models, see `TEAM_GUIDE.md`. Every formula here is taken from the code as it stands (file names are given so you can check), and every number that is a judgement call rather than a sourced value is flagged as one.

---

## Contents

1. [The question, and the shape of the answer](#1-the-question-and-the-shape-of-the-answer)
2. [Design principles (the "why" behind everything)](#2-design-principles)
3. [The pipeline at a glance](#3-the-pipeline-at-a-glance)
4. [Data: what goes in, and what it cannot tell us](#4-data)
5. [Stage 1: forecasting the season (weather models)](#5-stage-1-weather-models)
6. [Stage 2: testing every crop (scorers)](#6-stage-2-crop-scorers)
7. [Stage 3: from 100 futures to one answer (aggregation)](#7-stage-3-aggregation)
8. [Stage 4: advice for the state (tiers and policy levers)](#8-stage-4-tiers-and-policy-levers)
9. [Stage 5: how much land should move (the optimiser)](#9-stage-5-the-land-allocation-optimiser)
10. [Stage 6: advice for a grower (goals and plain language)](#10-stage-6-the-grower-view)
11. [The Mandya satellite pilot (BAH2026 / CropVision)](#11-the-mandya-satellite-pilot)
12. [The software around the models](#12-the-software-around-the-models)
13. [How to judge the outputs](#13-how-to-judge-the-outputs)
14. [Assumptions register: every number, and where it comes from](#14-assumptions-register)
15. [Limitations, and what would improve the system most](#15-limitations-and-next-steps)
16. [How this maps onto the proposal](#16-how-this-maps-onto-the-proposal)
17. [Glossary](#17-glossary)
18. [References](#18-references)

---

## 1. The question, and the shape of the answer

KrishiSetu answers one question at the start of a sowing season:

> **For this district, which crops should be sown, in which month, how confident are we, and what would the state have to put in place to make them work?**

The answer has four layers, each built on the one before:

| Layer | Output | Who it serves |
|---|---|---|
| Feasibility | Can this crop survive here, sown in this month? With what probability? | Everyone |
| Ranking | Among the survivors, which do best (yield, water, income)? | Everyone |
| Policy | Which crops are *recommended*, *recommended with conditions*, or *discouraged*; which government levers unlock the conditional ones; how land could be reallocated | State departments, research bodies (Deliverable 1 and 2) |
| Grower | "Grow moong, sow in March, harvest in May, needs about 140 mm of watering, earns about ₹8,000/ha at MSP" | Individual and hobby growers |

The district is the unit of analysis because that is the finest level at which India publishes crop, yield and weather statistics consistently, and because it is the level at which seed orders, procurement plans and credit are organised before a season starts (the proposal's "decision-making stage").

---

## 2. Design principles

These choices shape every model below. When something looks odd, one of these is usually the reason.

**2.1 Biology first, economics second.** The proposal asks for a two-fold approach: first rule out crops that would fail biologically, then rank the survivors. So water and temperature are *hard* rules that decide feasibility, while everything else (local history, yield, price, income) only changes the ranking. An economic factor can never make an infeasible crop feasible.

**2.2 MSP as the economic anchor.** The proposal deliberately limits the economics to government procurement prices (MSP), because MSP already folds in production costs, demand-supply, inter-crop parity and terms of trade (CACP's mandate). Using it avoids building a separate, inconsistent market model. Export, import and mandi-price effects are left to the policy brief.

**2.3 Uncertainty is an output, not an embarrassment.** A single forecast pretends to know whether next season is wet or dry. Instead, the probabilistic weather models produce **100 plausible seasons**, every crop is tested in each, and the result is reported as a probability ("feasible in 79% of futures") plus a bad-year figure. A crop that is excellent on average but fails one year in three is a different policy proposition from one that is merely good every year.

**2.4 Be explicit about what is real.** Every placeholder is labelled in the code, the dashboards and this document. The ML model reports whether it beats a naive baseline. The dashboards show a "Read before quoting" panel generated from the actual run. When data is missing, the system says so rather than inventing a number.

**2.5 Plug-ins, not rewrites.** Weather models and scorers are interchangeable components registered by name (`krishi/registry.py`). This let us add better models (FAO-56, income) *next to* the originals, so earlier results stay reproducible and every model can be compared against every other with one command.

**2.6 Use the standard method where one exists.** For crop water use, FAO-56 is the international standard (it is what CROPWAT, state irrigation departments and CropVision use). Inventing a bespoke water formula would be harder to defend and impossible to compare.

**2.7 Bounded change.** The proposal asks for recommendations that are "bounded" rather than open-ended, because pushing too much land into one crop crashes its price. The optimiser therefore moves land gradually and caps each crop's gain.

---

## 3. The pipeline at a glance

```
                               ┌──────────────────────────────────────────────┐
 Kaggle district dataset ────► │ krishi/data.py  clean, standardise, guess units │
 (weather, area, production)   └──────────────────────────────────────────────┘
                                        │                         │
                     weather history per (district, year, season)   crop history: where grown, yields
                                        │                         │
                         ┌──────────────▼─────────────┐            │
 STAGE 1                 │ WEATHER MODEL (pick one)    │            │
                         │ linear_trend | ar_trend |   │            │
                         │ bootstrap                   │            │
                         └──────────────┬─────────────┘            │
                       1 or 100 monthly forecasts (temp, rain, humidity, wind)
                                        │                         │
 FAO-56 / FAO-33 table ──┐              │                         │
 MSP datasheet ──────────┤   ┌──────────▼─────────────────────────▼───┐
 satellite ET0 (Mandya) ─┴─► │ CROP SCORER (pick one)                  │   STAGE 2
                             │ rule_based | ml_yield | economic |      │
                             │ fao56 | income                          │
                             └──────────┬─────────────────────────────┘
                every crop × sowing month × future: feasible? score, water, yield, income
                                        │
                             ┌──────────▼───────────┐
                             │ aggregate.py          │   STAGE 3
                             │ P(feasible), expected │
                             │ score, bad year       │
                             └───┬──────────┬───────┘
                                 │          │
              ┌──────────────────▼──┐   ┌───▼──────────────────────┐
 STAGE 4      │ tiers + conditions  │   │ goal re-ranking +         │  STAGE 6
              │ + policy levers     │   │ plain-language reasons    │
              └──────────┬──────────┘   └───────────────────────────┘
              ┌──────────▼──────────┐          grower dashboard /grow
 STAGE 5      │ land allocation LP  │
              │ (income scorer)     │
              └─────────────────────┘
                 policy dashboard /policy · Mandya pilot /mandya
```

Running example used throughout: **Mandya district, Karnataka, forecast starting December, `bootstrap` weather, `income` scorer, 200 mm of irrigation available per crop season.**

---

## 4. Data

### 4.1 The district dataset (Kaggle: `vihith12/crop-yield-prediction-dataset`)

One row per district × year × season × crop, with area, production, and that season's temperature, precipitation, humidity, wind, soil type and N/P/K. Loaded and cleaned in `krishi/data.py`.

**Why this dataset:** it is the only openly available table that puts district-level crop outcomes and weather side by side across many years for all of India, which is exactly what both the weather models (need weather history) and the scorers (need where-is-what-grown and yields) require.

**What it cannot tell us, and how the design copes:**

| Limitation | Consequence | How we handle it |
|---|---|---|
| Seasons, not months | Cannot see that July is wetter than June | `SEASON_MONTHS` in `krishi/config.py` maps seasons to months (Kharif = Jun–Oct, Rabi = Nov–Mar, …). A month's value is the average of the seasons covering it. Neighbouring months often come out identical; this is a known artefact. |
| Rainfall unit undocumented | Water checks could be off by a factor of 30 | Unit guessed from the data (median < 25 ⇒ mm/day, else mm/season), printed every run, shown on the dashboard, overridable. |
| Mean temperature only (no min/max, no sunshine) | Cannot use the full Penman-Monteith ET formula | Blaney-Criddle ET0, which needs only mean temperature (section 6.4), replaced by measured ET0 where satellite data exists. |
| No coordinates | Latitude needed for daylength | State centroid latitudes (`STATE_LAT` in `krishi/agronomy.py`), district override for Mandya. |
| Production/area units undocumented | Income per hectare depends on them | Assumed tonnes and hectares (yield × 10 = quintals/ha). **Check one real row.** |

Cleaning: trims and lower-cases names, converts Kelvin to Celsius if temperatures exceed 100, drops rows without year, temperature or rainfall.

### 4.2 The MSP datasheet (`IMP MSP Datasheet.xlsx`)

Compiled by the team from CACP reports: for each marketing year and crop, projected A2+FL cost, projected C2 cost, recommended and announced MSP, all in ₹ per quintal. Loaded by `krishi/msp.py`, which finds the right sheet by its "Announced MSP" column, collapses variety rows to the base variety (lowest MSP), and maps sheet names to model crops.

**Why C2 and not A2+FL:** MSP is fixed at roughly 1.5 × A2+FL for almost every crop, so MSP/A2+FL is nearly constant and cannot distinguish crops. C2 (which adds rent and interest on owned land and capital) is the full economic cost, and MSP/C2 does vary between crops.

**Gap:** the sheet currently holds **kharif crops only**. Wheat, gram and mustard (rabi) have no MSP, and potato and onion have none at all. Adding rabi rows fixes this with no code change.

### 4.3 The crop parameter tables

There are two, used by different scorers:

- `krishi/crops.py`: the **original synthetic table** (water need, temperature, humidity, wind limits for 18 crops), textbook-style numbers with a small seeded jitter. Used by `rule_based`, `ml_yield` and `economic`. Kept unchanged so their results stay reproducible.
- `krishi/agronomy.py`: the **sourced water table** used by `fao56` and `income`. Kc and growth-stage lengths come from FAO-56 and the yield-response factor Ky from FAO-33, with a flag on every crop: `fao` (taken from the tables), `proxy` (FAO has no entry, nearest crop used) or `assumed` (no FAO-33 value). Temperature/humidity/wind ranges are still the synthetic ones.

The 18 crops: Rice, Wheat, Maize, Bajra, Jowar, Ragi, Gram, Tur, Moong, Urad, Groundnut, Soyabean, Sunflower, Cotton, Mustard, Potato, Onion, Sesamum. They cover the main cereals, millets, pulses and oilseeds (the proposal's diversification targets) plus two vegetables. Sugarcane and other crops longer than the forecast horizon are excluded.

### 4.4 Crop profiles (`CROP_PROFILE` in `server/app.py`)

Common names, a crop group (for the icons), and an **indicative nutrition score** (pulses and millets high, staple cereals lower, cotton zero). Used only by the grower's "Most nutritious" goal. Placeholder until replaced with NIN's Indian Food Composition Tables.

### 4.5 Satellite data for Mandya (`data/mandya/`)

A compact import from the BAH2026 project; see section 11.

---

## 5. Stage 1: weather models

**Job:** produce the monthly weather (temperature, rainfall, humidity, wind) for the next N months (default 8) in the chosen district, either as one forecast or as 100 plausible ones.

**Why not a "real" forecast?** No model here has atmospheric information (pressure, sea-surface temperature, ENSO state), and the data is seasonal. What these models can honestly provide is **climatology with a trend and realistic year-to-year variability**: "what Dec–Jul usually looks like in this district, given how it has been drifting, and how much it swings." For a pre-season planning tool, that is the right level of claim.

### 5.1 The shared skeleton (`krishi/weather/forecaster.py`)

For every season s and variable v:

1. Take the **last 15 years** of that season's values in the district. If the district has fewer than 4 years for that season, fall back to the state average.
2. Fit a straight line: `value = slope × year + intercept` (`fit_trends`).
3. Predict the season value for the target year, then spread seasons over months (average of all seasons covering a month).
4. Convert rainfall to mm per month using the detected unit.

*Why 15 years:* long enough to estimate a trend and variability, short enough that the trend reflects recent climate rather than the 1990s. *Why a straight line:* with ~15 points per series, anything more flexible overfits; a line captures warming and drying trends without inventing curvature. *Why the state fallback:* small districts have patchy records; the state average is a better guess than nothing.

### 5.2 `linear_trend` (baseline, deterministic)

The trend line only, clipped to the minimum and maximum ever observed so a steep trend cannot extrapolate to impossible values.

*Why keep it:* simplest possible model, fully explainable, and the reference that every other model must beat. *Weakness:* claims one certain future; cannot express "a dry year is possible".

### 5.3 `ar_trend` (probabilistic, parametric)

Real years scatter around the trend, and a wet year makes the next one slightly more likely to be wet. This is modelled as an **AR(1) process** on the residuals e (actual − trend):

```
e_t = φ · e_(t−1) + noise,     noise ~ Normal(0, σ·√(1 − φ²))
```

- φ (persistence) is the correlation between consecutive-year residuals, estimated only if there are at least 5 consecutive-year pairs, and clipped to [−0.5, 0.9] (otherwise 0).
- σ is the residual standard deviation (with n − 2 degrees of freedom, because the trend used two parameters).
- The noise variance σ²(1 − φ²) is chosen so the simulated residuals have the same long-run variance as history.
- Simulation starts from the last observed residual and steps forward year by year. For a target several years past the data, the persistence fades (φ^gap) and the spread settles at historical variability.
- Values are clipped to the observed range ± 10% of its span and to physical limits (rain and wind ≥ 0, humidity 0–100).

*Why:* it is the textbook minimal model of year-to-year climate variability and it widens its uncertainty correctly when the data ends years before the forecast. *Weakness:* each variable is simulated independently, so a simulated year can be both very dry and very humid, which real years rarely are.

### 5.4 `bootstrap` (probabilistic, non-parametric; the dashboard default)

Instead of assuming a distribution, reuse real history: for each simulated future, draw **one random historical year** and add **that year's whole set of residuals** (every season, every variable) to the trend.

*Why it is the default:* because whole years are reused, real relationships survive. A dry Kharif comes with a hot Kharif and low humidity, as it did in the year it was drawn from. That matters a great deal for crops, where the damage comes from heat *and* drought together. It also needs no distributional assumption. *Weakness:* it can only replay years it has seen; with 15 years of history there are only ~15 distinct "weather personalities".

### 5.5 How the weather models are judged: the backtest

Every run refits the model **without the last 3 years**, predicts them, and compares (`backtest` in `forecaster.py`):

- **MAE** (mean absolute error) of seasonal temperature and rainfall: how far off the central forecast is. Lower is better.
- **cov80**, for probabilistic models: the share of held-out real values that fell inside the model's 10th–90th percentile band. **Ideal ≈ 0.80.** Much lower means the model is overconfident (real years fall outside its range); near 1.0 means it is uselessly vague.

*Why coverage and not just MAE:* the three models share the same trend line, so their MAEs are similar. What distinguishes them is whether their uncertainty is honest, and coverage measures exactly that. With only 3 held-out years × a few seasons, cov80 is noisy; do not over-read a single run.

---

## 6. Stage 2: crop scorers

**Job:** given one monthly forecast, test every crop for every sowing month whose growing window fits inside the forecast, and return for each option: `feasible` (yes/no), `score` (higher is better), plus diagnostics.

A crop's **growing window** is its season length in months, starting at the sowing month. With an 8-month horizon and a 4-month crop, there are 5 possible sowing months to test.

There are five scorers. The first three are the originals; the last two are the upgrades and are the dashboard defaults.

| Scorer | Water | Ranking adds | Status |
|---|---|---|---|
| `rule_based` | flat rule | humidity, wind, local history, yield history | baseline |
| `ml_yield` | flat rule | gradient-boosting yield prediction | experimental, skill-gated |
| `economic` | flat rule | MSP/C2 margin per quintal | superseded by `income` |
| `fao56` | **FAO-56 water balance + FAO-33 yield loss** | as rule_based | sourced water physics |
| `income` | FAO-56 | **income per hectare at MSP** | **default** |

### 6.1 `rule_based` (`krishi/scoring/rule_based.py`)

For each crop and window:

| Factor | Rule | Type | Why |
|---|---|---|---|
| Water | supply = 0.8 × window rain + irrigation; ratio = supply / water need; pass if ratio ≥ 0.85; score = min(ratio, 1), mild penalty above 1.5 (waterlogging) | **hard** | Water is the first thing that kills a crop. 0.8 approximates the share of rain that reaches the roots. |
| Temperature | trapezoid: 1 inside the optimal range, falling linearly to 0 at the absolute limits, averaged over the window; pass if ≥ 0.4 | **hard** | Outside its tolerance a crop fails regardless of anything else. |
| Humidity | 0.5 + 0.5 × humidity suitability | soft (can halve) | Affects disease and pollination, rarely fatal on its own. |
| Wind | 1 unless mean wind exceeds the crop's limit, then max(0.5, limit/wind) | soft | Lodging risk. |
| Local history | 1.0 if grown in the district that season, 0.85 if only in the state, 0.5 if neither | soft | Seed, know-how and markets exist where a crop is already grown. Adoption risk, not biology. |
| Yield prior | district yield ÷ national yield for the crop, mapped to 0–1 (0.5 = national average) | soft, 30% weight | Districts that historically do well with a crop probably have suitable soils and practices. |

```
score    = temperature × water × humidity × wind × local_history × (0.7 + 0.3 × yield_prior)
feasible = water passed AND temperature ≥ 0.4
```

*Why multiply:* factors interact; a crop that is perfect on water but marginal on temperature should be pulled down by both, and any factor at zero should zero the score.

*Main weakness, and the reason for FAO-56:* a crop's water need is a single number regardless of when it is sown, and evaporation is ignored. Sowing groundnut in December (cool, low evaporation, then a hot dry February) and in April are treated as needing the same water. They do not.

### 6.2 `ml_yield` (`krishi/scoring/ml_yield.py`)

Same rules, plus a machine-learning model of how well a crop actually yielded in similar weather.

- **Target:** *relative yield* = (production / area) ÷ that crop's national average yield, clipped at the 99th percentile. Dividing by the crop's own average makes potato (~200 q/ha) and sesame (~4 q/ha) comparable.
- **Features:** season temperature, precipitation, humidity, wind, N, P, K, soil type, season, crop.
- **Model:** scikit-learn `HistGradientBoostingRegressor` (200 trees, learning rate 0.08, 31 leaves). *Why gradient boosting:* it handles non-linear interactions (a crop that likes heat only when water is sufficient), mixed numeric and categorical features and missing values, without much tuning. The literature review's finding that ensemble tree methods (Random Forest, XGBoost) outperform single models on crop data points the same way.
- **Use:** score = rule_core × (0.4 + 0.6 × clip(predicted relative yield / 2, 0, 1)). Feasibility is unchanged.
- **Skill gate:** it is trained on older years and tested on the last 3, and compared with the naive baseline "always predict the national average" (relative yield 1.0). **If its held-out MAE is not clearly below the baseline MAE, it has no skill and should not be used.** The dashboard prints this check automatically. On the synthetic test data it does *not* pass, which is expected (the test yields are mostly noise).

*Caveat:* it learns associations from season-average weather, not causes.

### 6.3 `economic` (`krishi/scoring/economic.py`)

Rule-based feasibility, then a re-rank by MSP margin per quintal:

```
margin_c2  = MSP / C2 − 1
econ_score = clip(margin_c2 / 0.30, 0, 1)          (a 30% margin over full cost = full marks)
score      = rule_based_score × (0.6 + 0.4 × econ_score)
```

Unpriced crops get the median econ_score (no bonus, no penalty). *Limitation that motivated `income`:* a per-quintal margin ignores how many quintals a hectare produces and whether drought cuts the harvest.

### 6.4 `fao56`: the FAO-56 crop water balance (`krishi/scoring/fao56.py`, `krishi/agronomy.py`)

**Why this model.** FAO Irrigation and Drainage Paper 56 is the international standard for crop water requirements. It separates *what the atmosphere demands* (reference evapotranspiration, ET0) from *how much of that a particular crop at a particular growth stage uses* (crop coefficient, Kc). This captures what the flat rule could not: the same crop needs more water in a hot dry month than a cool one, and more at flowering than at sowing. FAO-33 then translates a water shortfall into a yield loss, crop by crop. All parameters are published, so every number can be traced.

The balance runs **month by month over the growing window**, separately in each of the 100 weather futures.

**Step 1: reference evapotranspiration ET0 (mm/day).**

- Ordinary districts: **Blaney-Criddle** (FAO-24):
  `ET0 = p × (0.46 × T_mean + 8)`, where p is the mean daily percentage of annual daytime hours for that month and latitude (FAO-24 table, interpolated).
  *Why Blaney-Criddle:* it is the FAO-endorsed method when only mean temperature is available, which is our situation. The full Penman-Monteith method needs min/max temperature, radiation or sunshine, humidity and wind at the daily scale. *Accuracy:* roughly ±20–25%, typically under-estimating in hot, dry, sunny months.
- Pilot districts (Mandya): **measured ET0** from the satellite/reanalysis data for the months it covers (Dec–May), computed by CropVision with Penman-Monteith from ERA5-Land. See section 11.

**Step 2: crop coefficient Kc by growth stage.** FAO-56 divides a season into four stages with tabulated lengths (days) and three Kc values:

```
Kc
1.2 |            ___________
    |           /           \
    |          /             \___  Kc_end
0.3 |_________/
    | initial | develop | mid  | late |
```

The curve is sampled daily and averaged within each month of the window (`monthly_kc`). Example, maize (FAO-56): Kc 0.30 / 1.20 / 0.60, stages 20/35/40/30 days. The season is stretched over its whole number of months.

**Step 3: crop water demand.** `ETc_month = Kc_month × ET0_month × days_in_that_month_of_season`. For **rice**, 3 mm/day is added for percolation and seepage from puddled fields, which Kc alone does not capture (an assumption, standard in CROPWAT-style rice planning).

**Step 4: effective rainfall** (USDA Soil Conservation Service formula, as used in FAO CROPWAT), monthly:
```
Peff = P × (125 − 0.2 P) / 125      if P ≤ 250 mm
Peff = 125 + 0.1 P                   if P > 250 mm
```
*Why:* not all rain is usable. Light showers evaporate, heavy downpours run off; the formula captures this diminishing usefulness.

**Step 5: soil, irrigation and actual water use**, month by month:
```
available  = soil store + Peff
irrigation = min(shortfall, irrigation budget remaining)      (farmers water when the crop is short)
ETa        = min(ETc, available + irrigation)                 (water the crop actually gets)
soil store = min(100 mm, available + irrigation − ETa)        (surplus carried forward)
```
The soil store starts half full (50 mm). The irrigation budget is the "irrigation per season" setting (or the grower's water choice: 0, 150, 350 or 700 mm). *Why a bucket:* surplus rain in one month genuinely helps the next. 100 mm is a typical readily available root-zone store for field crops (a simplification; it varies with soil and rooting depth).

**Step 6: yield response to water stress** (FAO-33):
```
relative yield  Ya/Ym = 1 − Ky × (1 − ΣETa / ΣETc)
```
Ky says how sensitive a crop is: Ky > 1 (maize 1.25, pulses ~1.15) means yield falls *faster* than water; Ky < 1 (groundnut 0.70, sorghum 0.90) means the crop tolerates deficits.

**Step 7: feasibility and score.**
```
water passes   if ΣETa / ΣETc ≥ 0.75            (the crop gets at least three-quarters of its demand)
feasible       = water passes AND temperature ≥ 0.4
score          = temperature × relative_yield × humidity × wind × local_history × (0.7 + 0.3 × yield_prior)
```
Relative yield replaces the old water score, so water stress now reduces the score in proportion to its effect on the harvest.

**Worked example 1: moong in Mandya, sown in March** (measured ET0 6.45, 5.62, 4.44 mm/day for Mar–May; using that season's satellite rain 21.6, 78.1, 235 mm for illustration; 200 mm irrigation budget):

| | Mar | Apr | May | Season |
|---|---|---|---|---|
| Kc (stages 15/25/25/15 = 80 days) | 0.47 | 0.96 | 0.85 | |
| ETc (mm) | 80 | 144 | 101 | **326** |
| Effective rain (mm) | 21 | 68 | 147 | 236 |
| Irrigation used (mm) | | | | **85** |
| ETa / ETc | | | | 1.00 |
| Relative yield (Ky 1.15) | | | | **100%** |

Moong is short, sown into the April–May pre-monsoon rains, and needs only 85 mm of watering: feasible with full yield.

**Worked example 2: groundnut in Mandya, sown in December** (ET0 3.43, 4.92, 6.78, 6.45; rain 40.9, 5.2, 0.5, 21.6; same 200 mm budget):

| | Dec | Jan | Feb | Mar | Season |
|---|---|---|---|---|---|
| Kc (25/35/45/25 = 130 days) | 0.42 | 0.90 | 1.15 | 0.94 | |
| ETc (mm) | 47 | 144 | 253 | 197 | **641** |
| Effective rain (mm) | 38 | 5 | 0 | 21 | 65 |
| Irrigation used (mm) | | | | | **200 (budget exhausted)** |
| ETa / ETc | | | | | **0.49** |
| Relative yield (Ky 0.70) | | | | | **64%** |

Peak demand lands in February, the driest month, when the irrigation budget has already run out. ETa/ETc = 0.49 < 0.75, so this future fails the water rule, and even the yield it would get is 64%. The old flat rule could not see this: it compares a fixed need with total supply and ignores *when* the water is needed.

### 6.5 `income`: income per hectare at MSP (`krishi/scoring/income.py`)

Builds on `fao56` and turns its output into money:

```
Y_norm     = normal yield (q/ha): district's last 10 years, else state, else national
income     = MSP × Y_norm × relative_yield  −  C2 × Y_norm        (₹/ha, net over full cost)
margin_adj = (MSP / C2) × relative_yield − 1                       (= income / cost)
score      = fao56_score × (0.6 + 0.4 × clip(margin_adj / 0.30, 0, 1))
```

*Why this form:* water stress cuts the harvest but **not the cost**: seed, labour, fertiliser and land rent are spent whether or not the rains come. So a drought year can turn a profitable crop into a loss, and the model shows that. C2 per quintal × normal yield gives the cost per hectare, because that is how CACP builds the per-quintal figure in the first place.

Continuing worked example 2: groundnut MSP ₹7,517/q, C2 ₹6,225/q, say Y_norm = 12 q/ha. At full yield income is (7,517 − 6,225) × 12 ≈ **+₹15,500/ha**; at 64% yield it is (7,517 × 0.64 − 6,225) × 12 ≈ **−₹16,600/ha**. The same crop, sown in the wrong month, flips from profit to loss.

Across the 100 futures this gives an **expected income** and a **bad-year income (10th percentile)**, which the optimiser uses.

*Limits:* C2 per quintal is CACP's all-India figure, not district-specific; MSP is a floor price that is only procured at scale for some crops (paddy and wheat above all); crops without an MSP row or a yield record get no income and a neutral economic score.

---

## 7. Stage 3: aggregation

`krishi/scoring/aggregate.py`. For each (crop, sowing month), across all futures:

| Quantity | Definition | Why |
|---|---|---|
| `p_feasible` | share of futures where water and temperature both pass | the headline risk number |
| `p_water_ok` | same, water only | separates drought risk from heat/cold risk |
| `exp_score` | mean of (score if feasible, else 0) | **the ranking value**: a crop that fails in a third of futures is penalised by a third |
| `score_p10` | 10th percentile of the same | a "bad year" outcome for risk-averse planners |
| `etc_mm`, `irr_mm`, `rel_yield`, … | averages across futures | FAO-56 diagnostics |
| `income_rs_ha`, `income_p10` | mean and 10th percentile income | expected and bad-year money |

The **recommendation** is the highest `exp_score` among options with `p_feasible ≥ min_prob` (default 0.5). If nothing clears the bar, the best option overall is shown and flagged.

*Why count infeasible futures as 0 rather than drop them:* dropping them would make a crop that fails half the time look as good as one that never fails. *Why a probability threshold on top:* a crop with a high average but 40% failure risk should not be the headline recommendation even if its average is highest; the threshold makes that a visible, adjustable choice.

With the deterministic `linear_trend` model there is one future, so p_feasible is just 0 or 1.

---

## 8. Stage 4: tiers and policy levers

`server/app.py` (`classify`, `TIER_RULES`, `LEVERS`).

**Why tiers:** the proposal asks the dashboard to label crops *recommended*, *recommended with conditions* or *discouraged*. Raw scores are not actionable for a department; tiers are.

| Tier | Rule |
|---|---|
| **Discouraged** | P(feasible) below the threshold, or expected score below 0.20 |
| **Recommended** | P(feasible) ≥ 0.80, expected score ≥ 0.50, **and no conditions** |
| **Recommended with conditions** | everything else |

**Conditions are the bridge to Deliverable 2.** Each condition is a specific barrier, and each maps to the government intervention that would remove it:

| Condition | Raised when | Policy lever |
|---|---|---|
| Weather risk | P(feasible) < 0.80 | Crop insurance (PMFBY) and a contingency seed plan |
| Needs irrigation | effective rain covers < 85% of water need | Assured / micro-irrigation; check block groundwater |
| Yield loss from water stress | FAO-56 relative yield < 85% | Protective irrigation at critical stages, or a shorter variety |
| Not grown locally | crop not recorded in the district | Extension: demo plots, training, certified seed |
| Marginal temperature | temperature score < 0.70 | Heat/cold-tolerant varieties, or a shifted sowing date |
| No MSP | crop has no MSP | Procurement centre / price support / market linkage |
| Thin MSP margin | MSP over C2 < 10% | Input-cost support or credit at sowing |
| Loss-making at MSP | income scorer: negative income per hectare | Price or input-cost support before promoting |
| Measured water stress | Mandya: satellite moisture stress ≥ 0.6 in the crop's months | PMKSY micro-irrigation, prioritised in high-urgency areas |
| Moderate score | no other condition, but expected score < 0.50 | Agronomic review before promoting |

The "Policy levers needed" panel then counts, for each lever, how many conditional crops it would unlock. That ranking is a ready-made priority list for the advisory brief: the lever that unlocks the most crops is where state support buys the most diversification.

**These thresholds are judgement calls**, chosen to be easy to explain and shown on the page. They live in `TIER_RULES` and `LEVERS` and should be agreed by the team, not taken as model outputs.

*A known consequence:* in a dry season almost every crop needs some irrigation, so few or none reach "Recommended". That is an accurate description of Rabi in a water-stressed district, but a "Recommended if irrigated" tier would be a one-line change if the team prefers that framing.

---

## 9. Stage 5: the land allocation optimiser

`krishi/allocate.py`. Shown on the policy page ("Land allocation") and the Mandya page.

**Why an optimiser:** tiers say *which* crops; a department also needs *how much*. The proposal's interdisciplinary plan names linear programming explicitly ("calculate the feasible shift in land allocation to a new crop without disturbing market dynamics"). An optimiser also makes trade-offs explicit and gives shadow prices, which say which constraint is actually holding the district back.

**The linear programme.** Choose hectares x_c for each crop:

```
maximise    Σ_c  v_c · x_c
            v_c = (1 − risk) × expected income_c + risk × bad-year income_c        (₹/ha)

subject to  Σ_c x_c                     ≤  free land
            Σ_c irr_c · x_c             ≤  (1 + water change) × today's irrigation use − held crops' use
            (1 − max drop) · today_c    ≤  x_c  ≤  today_c + max gain × total land
            Σ_pulses x_c                ≥  pulse minimum × total land
```

Solved with SciPy's HiGHS solver.

**Where the numbers come from:**

- v_c and irr_c: the `income` scorer's best sowing month per crop (highest risk-adjusted income among options feasible in ≥ min_prob of futures) and its FAO-56 irrigation need.
- today_c: the district dataset (latest year, the season of the first forecast month), or in Mandya the satellite crop map.
- Total land = today's area of the modelled crops + usable fallow (Mandya only).
- **Held crops** (no MSP, no yield record, or no feasible sowing month) stay at today's area; their water still counts in today's use.

**Why each constraint:**

| Constraint | Why |
|---|---|
| Land | You cannot plant more than you have. |
| **Water ≤ today** (default) | Reallocation should mean *more income per drop*, not more drops. In groundwater-stressed regions (NITI Aayog's CWMI), recommending more irrigation is the problem, not the solution. The slider lets you explore "what if 20% more water were available". |
| Max gain per crop (10% of land) | Stands in for the proposal's price-arrival ceiling: push too much land into one crop and its mandi price collapses. Without arrivals-price data, a cap on expansion is the honest substitute. |
| Max drop per crop (50%) | Farmers do not abandon a crop overnight; change is gradual. |
| Pulse minimum (default 0) | A lever for the proposal's nutrition and import-substitution argument (GHI ranking, pulse imports). |
| Risk weight (30% on the bad year) | Planners are risk-averse; a crop that loses heavily in a bad year should count for less than its average suggests. |

**Shadow prices.** The solver reports, for each binding constraint, how much the objective would rise if it were relaxed by one unit:

- **Land**: ₹ per extra hectare.
- **Water**: ₹ per extra 1,000 m³ of irrigation water. If this is high, water, not land, is what limits the district, and investment in water efficiency (PMKSY) has a measurable return.

In the Mandya demo, water is the binding constraint and much of the usable fallow stays idle: with no more water than today, the fallow cannot be cropped profitably. That is itself a policy finding (fallow is a water problem, not a land problem).

**Outputs:** hectares per crop today and optimal, the change, income and irrigation per hectare, total income and water before and after (₹ crore, million m³), land used and left idle, the binding constraints and their shadow prices.

**Limits:** linear, so prices do not fall as supply rises (the max-gain cap stands in); one season at a time; MSP prices; it inherits every limit of the income scorer.

---

## 10. Stage 6: the grower view

`POST /api/grow` in `server/app.py`; page `/grow`.

**Why a separate view:** the proposal's methodology names a second dashboard "for individual users based on selected objectives such as profitability, sustainability, nutritional value, or cultivation preferences". A grower does not want tiers, shadow prices or P(feasible); they want *what, when, how much water, how much money, what could go wrong*, in plain words.

**Fixed model choices** (so the grower is never asked to pick a model): `bootstrap` weather with 100 futures, 8-month horizon, `income` scorer (or `fao56` if no MSP sheet), feasibility threshold 0.5.

**Inputs:** location; start month; water available (rain only / a little / regular / plenty = 0 / 150 / 350 / 700 mm per season); goal.

**Goal re-ranking.** For each crop, its best sowing month is taken, then:

```
match = expected score / best expected score                              (goal: best harvest)
match = 0.5 × expected score / best + 0.5 × goal_fit                       (any other goal)
```

| Goal | goal_fit | Why |
|---|---|---|
| Save water | 1 for the least thirsty passing crop, 0 for the thirstiest (FAO-56 water need) | sustainability objective |
| Most nutritious | crop's nutrition score (cotton dropped) | nutrition objective |
| Easiest to grow | average of: grown locally, short season, P(feasible) | "cultivation preferences" |
| Earn more | income per hectare relative to the best passing crop | profitability objective |

The 50/50 blend keeps suitability in play: a nutritious crop that barely survives should not top the list.

**Plain-language translation:**

| Shown to the grower | Computed from |
|---|---|
| "Works in almost every year / most years / about half of years: a gamble" | P(feasible) ≥ 0.9 / ≥ 0.7 / lower |
| "Light drinker / Moderate water / Thirsty crop" | FAO-56 water need < 400 / < 700 / higher (mm) |
| "≈ N mm watering" | FAO-56 irrigation need |
| "≈ ₹X/ha profit" or "Loss at MSP" | income per hectare |
| "Why it suits you" | grown locally (or satellite hectares in Mandya), temperature fit, robustness, low water, nutrition, income; the reason matching the chosen goal comes first |
| "Watch out for" | the policy conditions, translated ("Rain covers only 33% of its water, so plan to water it (about 267 mm)") |

---

## 11. The Mandya satellite pilot

### 11.1 What BAH2026 / CropVision is

A separate project in `Developer/BAH2026`: satellite crop mapping and irrigation advisory for **Mandya district, Karnataka**. It builds a 30-band feature cube on Google Earth Engine at 250 m (437 × 375 cells of 6.25 ha each) from Sentinel-2 (optical), Sentinel-1 (radar), Landsat 8/9, MODIS (vegetation indices), CHIRPS (rainfall), ERA5-Land (temperature, dew point, soil moisture, potential evaporation), ESA WorldCover (land cover), JRC Global Surface Water, and ESA WorldCereal (crop labels). From that it produces:

- a **crop-type map** (Paddy, Sugarcane, Maize, Ragi/Millet, Fallow, Coconut), with labels from WorldCereal and a Random Forest (about 69% held-out accuracy, 92% agreement with the labels);
- a **FAO-56 water balance every 8 days** for Rabi 2024-25 (Dec–May): ET0, crop demand, rain, moisture stress (0 = wet, 1 = dry), irrigation urgency.

**CropVision describes what *is*; KrishiSetu recommends what *should be*.** The pilot joins them.

### 11.2 Why Mandya is worth integrating

Mandya is a canal-irrigated (KRS reservoir) district with heavy sugarcane and paddy alongside ragi: exactly the water-versus-crop-choice tension the proposal describes for Punjab and Haryana. And for one district we have something the national dataset lacks: **measured** evaporation, **measured** land use and **measured** water stress.

### 11.3 How the data enters the model

`tools/import_bah2026.py` copies the parts KrishiSetu needs (district statistics, the 23 eight-day periods rolled up to months, crop areas, 10 map layers) into `data/mandya/` (under 1 MB). No Earth Engine access is needed. `krishi/pilot.py` then serves it to the model:

| Part of KrishiSetu | Ordinary district | Mandya | Why |
|---|---|---|---|
| ET0 in the FAO-56 balance | Blaney-Criddle estimate | **measured ET0**, Dec–May | Removes the largest error in the water model, using the same method CropVision uses. |
| Rain | weather model, 100 futures | **still the weather model** | Satellite rain is one season; using it alone would mean planning for 2024-25 only. ET0 varies far less from year to year than rain, so measured ET0 is a sound stand-in for "these months"; one season of rain is not. |
| "Grown here" | dataset | satellite crop map, with hectares | Measured land use beats recorded statistics. |
| Optimiser baseline | dataset areas | satellite crop map + share of the 41,456 ha fallow | Real starting point, including the land that is currently unused. |
| Other land | — | sugarcane (34,550 ha) and coconut (15,144 ha) held fixed, with FAO-56 irrigation demand from measured ET0 | They are not KrishiSetu crops and have no MSP in the sheet, so they cannot be optimised, but their water use is the context. |
| Evidence condition | — | "Measured water stress" when satellite stress ≥ 0.6 in the crop's months | Direct evidence that irrigation fell short last season. |
| Older scorers | — | score × (1 − 0.5 × stress × min(1, water need / 800 mm)) | They have no water balance, so measured stress enters as a penalty instead. Not applied to FAO-56 scorers (that would double count). |

### 11.4 Findings the pilot generates

Computed from the data each run (`Pilot.findings`), for example:

- 26% of Mandya's cropland lay fallow in Rabi 2024-25, and which low-water crops could use it.
- Sugarcane holds 22% of cropland while most cropland was in critical irrigation urgency in 16 of 23 eight-day periods.
- Sugarcane needs about 923 mm of irrigation per hectare over Dec–May (FAO-56 with measured ET0), about 319 million m³ in all. Moving 10% of it would free about 32 million m³, enough to irrigate tens of thousands of hectares of a short pulse.
- Ragi is the anchor crop (38%); the driest month was February (stress 0.94, almost no rain against 130 mm of demand).

### 11.5 Checking KrishiSetu against the satellite

The Mandya page compares, month by month, KrishiSetu's weather model (rain with its 10–90% range) and its Blaney-Criddle ET0 against what the satellite measured. *Why:* it is the only place where the model's estimates can be checked against independent measurement. *Caveat:* it is one season, so a miss mixes model error with that particular year's weather; it is a sanity check, not a validation.

### 11.6 Known data issues

- One season only (Rabi 2024-25). The newer Kharif 2025 run (`BAH2026/ui_latest`, Mandya and Mysuru) lives on Google Drive and is not imported.
- CropVision's own "deficit" figure sometimes exceeds crop demand (e.g. May 2025), which is physically inconsistent, so KrishiSetu uses stress, rain and ET0 rather than that column.
- Crop labels come from WorldCereal, not field surveys. Pulses and oilseeds are not mapped, so "not mapped" does not mean "not grown".
- Mandya must exist in the district dataset for recommendations; if it does not, the satellite page still shows maps and water balance and says so.

---

## 12. The software around the models

- **`krishi/`**: the model package. `registry.py` lets any weather model or scorer be added with a decorator and appear everywhere automatically. `pipeline.py` builds the weather and scoring contexts for a region.
- **`server/app.py`**: a FastAPI layer. It loads the dataset once, caches each region's prepared data and fitted scorers, runs weather × scorer × aggregation exactly as the CLI does, then adds tiers, levers, the optimiser and the grower translation. No model logic lives in the web layer except those policy/grower translations, which are deliberately kept visible and editable.
- **Pages**: `/` (landing), `/grow`, `/policy`, `/mandya`. Shared design system in `krishi.css`. All charts are hand-drawn SVG with hover tooltips; colour palettes were checked for colour-blind safety.
- **`crop_reco.py`**: the command line, for scripted runs and `--compare`.
- **`tests/test_smoke.py`**: 11 tests covering every model combination, forecast shapes and physical ranges, agreement with the original script, MSP loading, FAO-56 physics (Kc follows the stages, ET0 plausible, more water never lowers yield), the income scorer and optimiser (respect land and water limits, never worse than today's mix), and Mandya's measured ET0.
- **Demo mode** (`python -m server --demo`): synthetic data with the real schema (including a Mandya district) so everything can be shown without the Kaggle download. Every page carries a "Sample data" banner in this mode.

---

## 13. How to judge the outputs

| Output | Check | Good sign |
|---|---|---|
| Rainfall unit | printed / shown on the dashboard | the median and range look like real rainfall for the region |
| Weather model | backtest MAE, cov80 | cov80 near 0.8; MAE similar across models |
| ML yield | held-out MAE vs baseline MAE | held-out clearly lower, otherwise ignore ml_yield |
| FAO-56 | water need per crop | moong ~300–400 mm, maize ~500–650, rice >1,000, in line with FAO tables |
| Income | normal yield shown in the row detail | rice ~20–40 q/ha, pulses ~5–10 q/ha (if 10× off, the unit assumption is wrong) |
| Optimiser | before vs after, binding constraint | income never falls (today's mix is always feasible); a binding water constraint with a positive shadow price |
| Mandya | model vs satellite chart | satellite rain mostly inside the model's 10–90% range; ET0 bias stated |
| Recommendations overall | **expert review and a back-test against what farmers actually planted** | not yet done; see section 15 |

---

## 14. Assumptions register

Every number that drives the outputs, where it lives, and whether it is sourced or a judgement.

| Value | Setting | File | Source / judgement |
|---|---|---|---|
| History window | 15 years | `forecaster.py` | judgement (recent climate vs enough points) |
| Minimum years per series | 4 | `forecaster.py` | judgement |
| AR persistence φ | estimated, clipped −0.5…0.9 | `ar_trend.py` | estimated; clip is judgement |
| Clip band | observed range ± 10% | `forecaster.py` | judgement |
| Backtest hold-out | 3 years | `forecaster.py` | judgement |
| Futures | 100 | CLI / API | judgement (stable percentiles at low cost) |
| Season → month map | Kharif Jun–Oct, Rabi Nov–Mar, … | `config.py` | team assumption, **check** |
| Effective rain (old scorers) | 0.8 × rain | `rule_based.py` | judgement |
| Water pass (old) | supply ≥ 0.85 × need | `rule_based.py` | judgement |
| Temperature pass | ≥ 0.4 | scorers | judgement |
| Local history factor | 1.0 / 0.85 / 0.5 | `rule_based.py` | judgement |
| Yield prior weight | 30% | scorers | judgement |
| ML weight | 60% | `ml_yield.py` | judgement |
| Economic weight, full margin | 40%, 30% | `economic.py`, `income.py` | judgement |
| Kc, stage lengths | per crop | `agronomy.py` | **FAO-56** (flagged proxies) |
| Ky | per crop | `agronomy.py` | **FAO-33** (flagged assumptions) |
| ET0 method | Blaney-Criddle; measured in Mandya | `agronomy.py`, `pilot.py` | **FAO-24**; ERA5 / FAO-56 |
| Daytime-hours table p | by latitude | `agronomy.py` | **FAO-24** |
| Latitudes | state centroids | `agronomy.py` | approximate |
| Effective rain (FAO-56 scorers) | USDA-SCS | `agronomy.py` | **USDA-SCS / CROPWAT** |
| Soil store | 100 mm, starts half full | `fao56.py` | simplification |
| Rice percolation | 3 mm/day | `agronomy.py` | common practice, assumption |
| Water pass (FAO-56) | ETa/ETc ≥ 0.75 | `fao56.py` | judgement |
| Temperature / humidity / wind ranges | per crop | `crops.py` | **synthetic placeholders** |
| Yield units | tonnes, hectares | `income.py` | assumption, **check** |
| MSP, C2 | per crop, latest year | MSP sheet | **CACP** (kharif only) |
| Tier thresholds | 0.80 / 0.50 / 0.20 / … | `server/app.py` | judgement, shown on page |
| Optimiser limits | gain 10%, drop 50%, water 0%, risk 30%, fallow 50% | `allocate.py` | judgement, sliders |
| Grower water levels | 0 / 150 / 350 / 700 mm | `server/app.py` | judgement |
| Nutrition scores | per crop | `server/app.py` | **indicative placeholders** |
| Satellite stress penalty (old scorers) | 0.5, 800 mm, flag 0.6 | `pilot.py` | judgement |

---

## 15. Limitations and next steps

In order of how much each would improve the recommendations:

1. **Source the temperature ranges** (FAO EcoCrop or ICAR). The water side is now sourced; the temperature side, which is the other hard rule, is not.
2. **Back-test the recommendations**, not just the weather: run the system on data up to year Y, compare its advice with what farmers planted in Y+1 and how it turned out, and have an agronomist review a few districts. The proposal promises this; the code has not done it yet.
3. **Price response.** Replace the optimiser's max-gain cap with a price that falls as arrivals rise, estimated from mandi arrivals and prices (Agmarknet). This is the proposal's oversupply ceiling.
4. **Rabi MSP rows** in the sheet (wheat, gram, mustard), so rabi crops get income figures.
5. **Monthly weather data** (IMD gridded), which would remove the identical-months artefact and allow Penman-Monteith ET0 everywhere.
6. **Groundwater availability** by block (CGWB), to set the optimiser's water budget from data rather than "today's use".
7. **Nutrition scores** from NIN's IFCT 2017.
8. **More pilots**: the Kharif 2025 CropVision run, and other districts where satellite data can be prepared.

---

## 16. How this maps onto the proposal

| Proposal says | Where it is |
|---|---|
| Rule out biological failures first, then rank survivors | hard water/temperature rules (section 6), ranking factors |
| Anchor economics to MSP | `economic`, `income` scorers |
| Account for water stress and groundwater | FAO-56 balance, water-capped optimiser, Mandya measured ET0 and stress |
| Account for climate variability | 100-future weather models, P(feasible), bad-year figures |
| "Recommended / with conditions / discouraged", with confidence | tiers, P(feasible) |
| How much land can safely shift; avoid oversupply | land allocation optimiser with max-gain cap |
| Ideal farm size | not implemented |
| Linear programming (Applied Mathematics) | `krishi/allocate.py` |
| Advisory brief: interventions that convert unsuitable to suitable | conditions → policy levers panel |
| Dashboard for individual users by objective (profit, sustainability, nutrition, cultivation preference) | grower dashboard goals |
| Pilot across representative regions | district-level everywhere; satellite deep-dive in Mandya |
| Backward testing against what farmers did | weather backtest done; recommendation back-test **not yet** (section 15) |
| Expert consultation | not yet |

---

## 17. Glossary

- **Kharif / Rabi / Summer**: monsoon season (sown Jun–Jul), winter season (sown Oct–Dec), hot dry season.
- **MSP**: Minimum Support Price, the government's announced procurement price per quintal.
- **CACP**: Commission for Agricultural Costs and Prices, which recommends MSP.
- **A2+FL / C2**: cost of cultivation without / with imputed rent and interest on owned land and capital. C2 is the full economic cost.
- **Quintal (q)**: 100 kg.
- **ET0 (reference evapotranspiration)**: water a reference grass surface would lose to the atmosphere, mm/day; the "thirst of the air".
- **Kc (crop coefficient)**: how a crop's water use compares with ET0 at each growth stage.
- **ETc / ETa**: crop water demand / water the crop actually gets.
- **Effective rainfall (Peff)**: the part of rain the crop can use.
- **Ky**: FAO-33 yield response factor; how fast yield falls when water falls short.
- **Blaney-Criddle**: an ET0 formula needing only mean temperature and daylength.
- **Penman-Monteith**: the full FAO-56 ET0 formula (temperature, humidity, wind, radiation).
- **Residual**: actual value minus the trend.
- **AR(1)**: a model in which each year's residual partly carries over from the last.
- **Bootstrap**: building new scenarios by resampling real past data.
- **MAE**: mean absolute error.
- **cov80**: share of real values inside the model's 10–90% band; ideal ≈ 0.8.
- **P(feasible)**: share of simulated futures in which a crop passes the hard rules.
- **Expected score**: average score across futures, counting failures as 0.
- **p10 / bad year**: the 10th percentile across futures.
- **Linear programme (LP)**: optimisation of a linear objective under linear constraints.
- **Shadow price**: how much the optimum improves per unit of a constraint relaxed.
- **Fallow**: cropland left unsown in a season.
- **PMKSY / PMFBY / NMSA / DAM**: national programmes for irrigation, crop insurance, sustainable agriculture, and digital agriculture.

---

## 18. References

- Allen, R. G., Pereira, L. S., Raes, D., & Smith, M. (1998). *Crop evapotranspiration: Guidelines for computing crop water requirements*. FAO Irrigation and Drainage Paper 56. FAO, Rome.
- Doorenbos, J., & Kassam, A. H. (1979). *Yield response to water*. FAO Irrigation and Drainage Paper 33. FAO, Rome.
- Doorenbos, J., & Pruitt, W. O. (1977). *Guidelines for predicting crop water requirements*. FAO Irrigation and Drainage Paper 24. FAO, Rome.
- USDA Soil Conservation Service effective-rainfall method, as implemented in FAO CROPWAT.
- Commission for Agricultural Costs and Prices (CACP), Price Policy reports (MSP, A2+FL and C2 costs).
- NITI Aayog (2018). *Composite Water Management Index*.
- Gosai et al. (2021), Kumar et al. (2021), Pudumalar et al. (2017), Rajak et al. (2017): ML crop recommendation literature cited in the proposal (tree ensembles outperforming single models).
- Kaggle dataset `vihith12/crop-yield-prediction-dataset`.
- CropVision (BAH2026): Sentinel-1/2, Landsat 8/9, MODIS MOD13Q1, CHIRPS, ERA5-Land, ESA WorldCover 2021, JRC Global Surface Water, ESA WorldCereal 2021.
- Huangfu & Hall (2018), HiGHS linear optimisation solver (via SciPy).
