# Weather outlook (policy dashboard)

## What you see

- **Rainfall** (mm per month): blue bars for the central forecast, with a vertical line from the 10th to the 90th percentile across futures.
- **Temperature** (°C): a line for the central forecast, with a shaded 10th–90th percentile band.
- Hover for values, humidity and wind.
- Pills underneath: the **backtest** (temperature and rainfall MAE; for probabilistic models, cov80).

## How it is calculated

- Central forecast: the weather model's prediction (for `bootstrap`, the 15-year trend).
- Bands: percentiles across the 100 simulated futures.
- Backtest: the model is refitted without the last 3 years and asked to predict them. **MAE** is the average error (lower is better). **cov80** is the share of real held-out values that fell inside the model's 10–90% band; **it should be near 0.80**. Far below means overconfident; near 1.0 means too vague.

## Why it is there

Every recommendation depends on this forecast. Showing it, with its uncertainty and its track record, lets a reader judge whether to trust what follows.

## Watch out for

- This is climatology with a trend, not a weather forecast.
- The dataset has seasons, not months, so some months repeat.
- The rainfall unit is guessed from the data and shown in the subtitle; if it is wrong, every water check is wrong.
- cov80 from 3 held-out years is noisy.

## Code

`krishi/weather/`; `krishi/pipeline.py` → `forecast_bands()`; `server/static/policy.html` → `renderWeather()`.
