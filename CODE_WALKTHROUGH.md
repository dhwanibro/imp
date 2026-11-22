# Code walkthrough: what exactly is happening in `crop_reco.py`

> **Note:** this document describes the ORIGINAL single-script baseline, now preserved as `legacy/crop_reco_v1.py`. The project has since been restructured into the `krishi/` package with more models. For the current architecture, models and flow, read `TEAM_GUIDE.md`. The baseline logic below is still what `--weather-model linear_trend --scorer rule_based` does (a test checks the forecasts match).

This document follows the script from top to bottom and explains what each part does and why. Function and constant names match the code.

---

## 0. The big picture

The script answers one question: **"Given this district's weather history, which crop should be sown in which month over the next 8 months?"**

It does that in four steps:

```
load data -> forecast monthly weather -> generate crop requirements -> score every (crop, sowing month)
```

Everything is plain pandas, numpy and one scikit-learn `LinearRegression`. There is no neural network. The point is a transparent baseline.

---

## 1. Constants at the top

```python
WEATHER_VARS = ["temperature", "precipitation", "humidity", "wind_speed"]
SEASON_MONTHS = {"kharif": [6..10], "rabi": [11,12,1,2,3], ...}
SEASON_SOW    = {"kharif": [6,7,8], "rabi": [10,11,12], ...}
```

- `WEATHER_VARS` are the four weather columns the model forecasts ("takes all weather data").
- `SEASON_MONTHS` says **which months a season covers**. The dataset has seasons, not months, so this is the bridge from seasonal values to monthly values.
- `SEASON_SOW` says **when crops of a season are usually sown**. It is used later to ask "is this crop normally grown when I would sow it?".

Both are assumptions, not facts from the dataset. Edit them freely.

---

## 2. Loading and cleaning the data

### `_find_col(df, *keys, exclude=())`
Finds a column whose lowercase name contains any of the keywords. It makes the loader tolerant to naming (`crop_year`, `Crop_Year`, `year`).

### `standardise(df)`
Turns the raw CSV into a clean table with fixed column names:

`state, district, year, season, crop, area, production, temperature, precipitation, humidity, wind_speed`

Steps:
1. Strip whitespace from column names.
2. Locate each column by keyword (`"temp"`, `"precip"` or `"rain"`, `"humid"`, `"wind"`, `"crop_name"`, ...).
3. Raise a clear error if year, temperature or precipitation cannot be found, and list what columns exist.
4. Convert numeric columns with `pd.to_numeric(..., errors="coerce")`.
5. Lowercase and strip the text columns (state, district, season, crop) and replace `_` with a space. This makes `"Kharif     "` and `"kharif"` the same season.
6. If the median temperature is above 100, assume Kelvin and subtract 273.15.
7. Drop rows missing year, temperature or precipitation.

### `load_dataset(csv=None)`
- With `--csv`, it reads that file.
- Otherwise it calls `kagglehub.dataset_download(...)`, walks the downloaded folder, and returns the first table that passes `standardise`. If none does, it prints every file with its columns and the reason it failed (this is what helped diagnose the schema).

### `detect_precip_mode(series)`
The dataset does not document the precipitation unit. The heuristic: take the median of the positive values. If it is **below 25**, it is treated as **mm/day**. Otherwise it is treated as **mm per season**. The result is printed, and `--precip-unit` overrides it. Getting this wrong changes rainfall by 10x or more, so check it.

### `pick_region(df, state, district)`
Chooses the (state, district) to model. If the requested district exists, use it. If not, it prints some valid names and falls back to the district with the most rows.

---

## 3. The weather model: `WeatherModel`

### The idea
The dataset has one weather value per (district, year, season). So for each **season** and each **variable**, the model learns a straight line: value versus year. To forecast a month, it plugs in that month's calendar year and reads off the line.

### `fit(primary, fallback=None)`
`primary` is the district's table of `year, season, temperature, ...`. `fallback` is the same at state level.

For each season:
1. Take the last `history_years` (15) years of that season.
2. Need at least **4 distinct years**. If the district has fewer, use the state's data. If neither has enough, that season is skipped.
3. For each variable, fit `LinearRegression` on year -> value.
4. Store the model together with the **minimum and maximum observed value**.

The stored min/max are used to **clip** predictions. A linear trend extrapolated over many years can drift to impossible values, so predictions are never allowed outside the range seen in history.

### `_predict(season, var, year)`
Runs the linear model for one year and clips it. Returns NaN if that variable has no model for that season.

### `_monthly(season, var, year)`
Calls `_predict`, then converts precipitation into **mm per month**:

| `precip_mode` | Conversion |
|---|---|
| `mm_day` | value x 30.4 |
| `mm_season` | value / number of months in the season |
| `mm_month` | unchanged |

Other variables are used as they are.

### `forecast(start, horizon=8)`
For each of the next `horizon` months:
1. Work out the month and calendar year.
2. Find the seasons that **cover that month** (via `SEASON_MONTHS`). If a month is covered by no fitted season, all fitted seasons are used.
3. For each variable, compute `_monthly` for each covering season and **average** them.
4. Output a row: `date, month, month_num, temp_c, rain_mm, humidity_pct, wind_speed`.

Example: in November, both `rabi` and `autumn` cover the month, so the November value is the mean of both seasons' predictions.

**Consequence:** months inside the same season look almost identical (for example Nov and Dec). That is a limitation of seasonal data, not a bug. Real monthly data would fix it.

### `backtest(wx, holdout=3)`
A sanity check. It refits the model without the last 3 years and measures the average absolute error (MAE) on those years for temperature and precipitation, in the dataset's own units. It needs at least 9 distinct years. It only tests the weather model, not the crop recommendation.

---

## 4. Fake ideal crop conditions

### `_BASE_CROPS`
A dictionary with, for each of 18 crops:

`(aliases, season_months, water_mm, temp_opt_lo, temp_opt_hi, temp_abs_min, temp_abs_max, hum_opt_lo, hum_opt_hi, wind_max)`

- **season_months**: length of the growth window (3 to 6 months).
- **water_mm**: total water needed over the season.
- **temp_opt_lo / hi**: the temperature range where the crop does best.
- **temp_abs_min / max**: outside this range the crop cannot grow.
- **hum_opt_lo / hi**: comfortable humidity range.
- **wind_max**: wind speed above which growth suffers.
- **aliases**: strings used to match the dataset's crop names. A leading `=` means exact match (so `=gram` matches "gram" but not "green gram" or "horse gram").

### `generate_crop_conditions(seed=42)`
Adds small random variation (water about +/-8%, temperatures about +/-1 degree, humidity +/-3, wind +/-10%) using a **seeded** random generator, so results are reproducible. Saved to `output/crop_conditions.csv`. The values are illustrative placeholders, not agronomic ground truth.

### `match_crop(name, crops)`
Maps a dataset crop name such as `"moong(green gram)"` or `"cotton(lint)"` to one of the 18 crop keys, using the aliases. Returns `None` if the crop is not modelled.

---

## 5. What the data says about each crop: `crop_stats`

This function returns three things:

1. **`prior`**: a 0 to 1 yield score per crop.
   - Yield = total production / total area.
   - It computes the crop's yield in the **district** (falling back to the **state**) and divides by the crop's **national** yield in the dataset.
   - `prior = clip(ratio / 2, 0, 1)`. So 0.5 means "same as national average", 1.0 means "twice the national average or better", 0 means "no yield".
   - Comparing each crop to **its own** national yield avoids favouring crops that simply have larger natural yields (potato versus sesamum).
   - If there is not enough data, the mapper uses 0.5 (neutral).
2. **`seen_district`**: for each crop, the set of seasons it was grown in this district.
3. **`seen_state`**: the same at state level.

---

## 6. The mapper: `CropMapper.evaluate`

This is where weather meets crop requirements. For **every crop** and **every possible start month** whose growth window fits inside the forecast, it computes one row.

Suppose the forecast has 8 months and a crop needs 4. Sowing can start at month 1, 2, 3, 4 or 5. Each start month is one candidate.

For each candidate window `w`:

### 6.1 Temperature suitability (`temp_score`)
A trapezoid function per month:
- 1.0 if the month's temperature is inside the optimal range,
- ramps linearly down to 0 at the absolute min/max,
- 0 outside.

`temp_score` is the **average over the months in the window**.

### 6.2 Rule-based water check (`water_check`)
```
supply = 0.8 x (sum of forecast rain in window) + irrigation_mm
ratio  = supply / water_need_mm
water_ok = ratio >= 0.85
```
- `0.8` (`EFFECTIVE_RAIN`) is the share of rain assumed to reach the crop.
- `irrigation_mm` is the `--irrigation` flag (default 350 mm per season).
- The water score is `min(ratio, 1)` normally. If `ratio > 1.5` it becomes `1.5 / ratio`, a mild waterlogging penalty for very wet windows.

### 6.3 Humidity factor (`humid_factor`)
Same trapezoid idea, with ramps of 25 percentage points outside the crop's comfortable range. The factor is `0.5 + 0.5 x humidity_score`, so it can reduce the score by at most half. It is never a hard fail.

### 6.4 Wind factor
If mean wind in the window is above the crop's `wind_max`, the factor is `max(0.5, wind_max / wind)`. Otherwise 1. Also never a hard fail.

### 6.5 "Is this crop grown here in this season?" (`seen_factor`)
1. Take the sowing month and find the seasons whose `SEASON_SOW` contains it.
2. If the crop was recorded in any of those seasons **in this district**: factor **1.0** (`grown_in = district`).
3. Else if seen **in the state**: factor **0.85** (`state`).
4. Else factor **0.5** (`none`).

This keeps the recommender from suggesting, for example, a crop that has never been grown in the area in that season.

### 6.6 The final score
```
score = temp_score x water_score x humid_factor x wind_factor x seen_factor
        x (0.7 + 0.3 x yield_prior)
```
The last term (`YIELD_WEIGHT = 0.3`) lets historical yield nudge the ranking by at most 30% without overriding the weather logic.

### 6.7 Feasibility
```
feasible = water_ok AND temp_score >= 0.4
```
Only water and temperature are hard rules. Everything else is a soft factor inside `score`.

The output is a table with one row per (crop, sowing month), sorted by score.

### Worked example (illustrative numbers, not from real data)
A 4-month crop that needs 500 mm of water, with a window whose forecast rain sums to 200 mm and irrigation of 350 mm:

- supply = 0.8 x 200 + 350 = 510
- ratio = 510 / 500 = 1.02, so `water_ok = True` and the water score is 1.0
- Suppose `temp_score = 0.9`, `humid_factor = 0.95`, `wind_factor = 1`, crop is grown in the district (`seen_factor = 1`), `yield_prior = 0.6`
- score = 0.9 x 1.0 x 0.95 x 1 x 1 x (0.7 + 0.3 x 0.6) = 0.9 x 0.95 x 0.88 = about **0.752**

### `best(table)`
Returns the top row among `feasible` rows. If none are feasible, it returns the top row overall and the script labels it "NOT feasible".

---

## 7. `main()`: the run order

1. Parse command-line arguments.
2. `load_dataset` and print a summary (row count, min/median/max of each weather variable, seasons found). **Read this summary.** It is where wrong units show up.
3. Decide the precipitation unit (`detect_precip_mode` or `--precip-unit`).
4. `pick_region` for the district.
5. Build weather tables: `wx_d` (district, by year and season) and `wx_s` (state), averaging over crops so each (year, season) has one weather value.
6. `WeatherModel.fit(wx_d, wx_s)`, print which seasons were modelled and the history range, then the backtest error.
7. `forecast(...)` and print the monthly table.
8. `generate_crop_conditions()` and save it.
9. `crop_stats(...)` to get yield priors and where crops are grown.
10. `CropMapper(...).evaluate(forecast)` gives the ranked table.
11. Save `weather_forecast.csv` and `crop_recommendations.csv`.
12. Print the top 10, the best feasible crop per sowing month, and the final one-line recommendation.

---

## 8. Why these design choices

| Choice | Reason |
|---|---|
| Linear trend per season | The simplest model that uses all weather data and can extrapolate forward. Easy to explain and to beat later. |
| Clip to observed range | Stops a trend line from producing impossible values years past the data. |
| Season-to-month mapping | The data has no months. This is the minimum needed to get a monthly forecast. |
| Hard rules only for water and temperature | These are the classic biological limits. Humidity, wind and yield history are softer signals, so they scale the score instead of vetoing crops. |
| Fake conditions in a separate table | Keeps the requirements swappable: replace the CSV/dict without touching the logic. |
| Yield relative to the national average | Makes yields comparable across crops with very different natural yield levels. |
| Output every option, not just the winner | Lets you inspect trade-offs and see why a crop lost. |

---

## 9. What would change with better data

| If you get... | Change... |
|---|---|
| Real monthly weather (IMD, NASA POWER, ERA5) | Replace the season-to-month mapping in `WeatherModel.forecast`, and use real seasonal/monthly forecasts, for example from IMD outlooks. |
| Real crop requirement tables | Replace `_BASE_CROPS` / `generate_crop_conditions` with the sourced data. The mapper reads the same columns. |
| Soil data use (`soil_type`, N, P, K) | Add another factor in `evaluate`, like `humid_factor`. |
| Crop coefficients and ET0 | Replace `water_check` with a proper water balance. |
| MSP and cost data | Add a second stage that ranks the `feasible` rows by expected profit. |

---

## 10. Quick glossary

- **Kharif / Rabi / Summer**: Indian cropping seasons (roughly monsoon, winter, and hot dry season).
- **MAE**: mean absolute error, the average size of the prediction error.
- **Trapezoid membership**: a score that is 1 in the ideal range, falls to 0 at the limits, and is 0 outside them.
- **Prior**: a starting weight from history, here how well a crop has yielded in the district compared with the national average.
- **Effective rain**: the share of rainfall that actually becomes available to the crop (the rest runs off or evaporates).
