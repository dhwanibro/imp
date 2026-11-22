"""Weather-model interface and shared helpers.

A weather model only has to answer ONE question at the seasonal level:

    predict_season(season, var, year) -> central value in the dataset's units

and, if it is probabilistic, also

    simulate(years, n, rng) -> {(season, var, year): array of n sampled values}

Everything else (spreading seasons over months, precipitation unit conversion,
building the forecast table, sampling an ensemble, backtesting) is done here once.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from ..config import FORECAST_COLS, MONTHS, SEASON_MONTHS, WEATHER_VARS
from ..units import precip_to_monthly


@dataclass
class WeatherContext:
    """Everything a weather model may use when fitting."""
    state: str
    district: str
    district_wx: pd.DataFrame            # columns: year, season, <weather vars>
    state_wx: pd.DataFrame | None        # same, averaged over the state (fallback)
    precip_mode: str                     # mm_day | mm_month | mm_season


@dataclass
class Trend:
    """Linear trend of one (season, variable) series plus what was observed."""
    slope: float
    intercept: float
    years: np.ndarray
    values: np.ndarray
    lo: float
    hi: float

    def at(self, year):
        return self.slope * np.asarray(year, dtype=float) + self.intercept

    @property
    def resid(self) -> np.ndarray:
        return self.values - self.at(self.years)


def fit_trends(ctx: WeatherContext, history_years: int = 15, min_years: int = 4) -> dict:
    """Linear trend per (season, variable). District data first, state data as fallback."""
    sources = [ctx.district_wx] + ([ctx.state_wx] if ctx.state_wx is not None else [])
    wx_vars = [v for v in WEATHER_VARS if v in ctx.district_wx]
    seasons = set().union(*[set(s["season"]) for s in sources])
    trends: dict = {}
    for season in seasons:
        if season not in SEASON_MONTHS:
            continue
        d = None
        for src in sources:
            cand = src[src["season"] == season].sort_values("year").tail(history_years)
            if cand["year"].nunique() >= min_years:
                d = cand
                break
        if d is None:
            continue
        for v in wx_vars:
            if v not in d:
                continue
            ok = d[v].notna().to_numpy()
            if ok.sum() < min_years:
                continue
            yrs = d["year"].to_numpy(float)[ok]
            vals = d[v].to_numpy(float)[ok]
            slope, intercept = np.polyfit(yrs, vals, 1)
            trends[(season, v)] = Trend(float(slope), float(intercept), yrs, vals,
                                        float(vals.min()), float(vals.max()))
    return trends


def bounded(var: str, trend: Trend, x, pad: float = 0.1):
    """Clip to the observed range (+pad of its span) and to physical limits. Works on arrays."""
    span = trend.hi - trend.lo
    x = np.clip(x, trend.lo - pad * span, trend.hi + pad * span)
    if var == "humidity":
        return np.clip(x, 0, 100)
    if var in ("precipitation", "wind_speed"):
        return np.clip(x, 0, None)
    return x


class SeasonalForecaster(ABC):
    name = "base"
    probabilistic = False

    def __init__(self, precip_mode: str = "mm_day", history_years: int = 15):
        self.precip_mode = precip_mode
        self.history_years = history_years
        self.keys: list = []                 # fitted (season, var) pairs; set by fit()

    # ---- what a model implements ---------------------------------------- #
    @abstractmethod
    def fit(self, ctx: WeatherContext) -> "SeasonalForecaster":
        ...

    @abstractmethod
    def predict_season(self, season: str, var: str, year: int) -> float:
        """Central forecast for one season/variable/year (dataset units, NaN if unavailable)."""

    def simulate(self, years: list, n: int, rng: np.random.Generator) -> dict:
        """Sampled values per (season, var, year). Default: deterministic (n identical copies)."""
        return {(s, v, y): np.full(n, self.predict_season(s, v, y))
                for (s, v) in self.keys for y in years}

    # ---- shared machinery ------------------------------------------------ #
    @property
    def seasons(self) -> list[str]:
        return sorted({s for s, _ in self.keys})

    @property
    def vars(self) -> list[str]:
        return [v for v in WEATHER_VARS if any(v == k[1] for k in self.keys)]

    def _assemble(self, start: pd.Timestamp, horizon: int, lookup) -> pd.DataFrame:
        """Seasonal values -> monthly table (average of the seasons covering each month)."""
        rows = []
        for k in range(horizon):
            d = start + pd.DateOffset(months=k)
            m = d.month
            row = {"date": d.strftime("%Y-%m"), "month": MONTHS[m - 1], "month_num": m}
            covering = [s for s in self.seasons if m in SEASON_MONTHS[s]] or self.seasons
            for v in self.vars:
                vals = []
                for s in covering:
                    x = lookup(s, v, d.year)
                    if x is None or np.isnan(x):
                        continue
                    vals.append(precip_to_monthly(x, s, self.precip_mode) if v == "precipitation" else x)
                row[FORECAST_COLS[v]] = round(float(np.mean(vals)), 2) if vals else np.nan
            rows.append(row)
        return pd.DataFrame(rows)

    def predict(self, start: pd.Timestamp, horizon: int = 8) -> pd.DataFrame:
        return self._assemble(start, horizon, self.predict_season)

    def sample(self, start: pd.Timestamp, horizon: int = 8, n: int = 100, seed: int = 0) -> list:
        """A list of plausible forecast tables (length 1 for deterministic models)."""
        if not self.probabilistic:
            return [self.predict(start, horizon)]
        rng = np.random.default_rng(seed)
        years = sorted({(start + pd.DateOffset(months=k)).year for k in range(horizon)})
        sim = self.simulate(years, n, rng)
        return [self._assemble(start, horizon, lambda s, v, y, j=j: sim[(s, v, y)][j])
                for j in range(n)]


def backtest(make_model, ctx: WeatherContext, holdout: int = 3, n: int = 200, seed: int = 0) -> dict:
    """Refit without the last `holdout` years and score on them.
    Returns MAE (dataset units) for temperature and precipitation, and for probabilistic
    models the share of held-out values inside the 10-90% band (ideal: about 0.8)."""
    d = ctx.district_wx
    years = sorted(d["year"].unique())
    if len(years) < holdout + 6:
        return {}
    cut = years[-holdout]
    s = ctx.state_wx
    train_ctx = replace(ctx, district_wx=d[d["year"] < cut],
                        state_wx=None if s is None else s[s["year"] < cut])
    m = make_model().fit(train_ctx)
    test = d[d["year"] >= cut]
    sim = m.simulate(sorted(int(y) for y in test["year"].unique()), n, np.random.default_rng(seed))

    errs = {"temperature": [], "precipitation": []}
    inside = {"temperature": [], "precipitation": []}
    for _, r in test.iterrows():
        for v in errs:
            key = (r["season"], v)
            if key not in m.keys or np.isnan(r[v]):
                continue
            yr = int(r["year"])
            errs[v].append(abs(m.predict_season(r["season"], v, yr) - r[v]))
            lo, hi = np.nanpercentile(sim[(r["season"], v, yr)], [10, 90])
            inside[v].append(lo <= r[v] <= hi)
    out = {}
    for v, short in (("temperature", "temp"), ("precipitation", "precip")):
        if errs[v]:
            out[f"{short}_MAE"] = float(np.mean(errs[v]))
            if m.probabilistic:
                out[f"{short}_cov80"] = float(np.mean(inside[v]))
    return out
