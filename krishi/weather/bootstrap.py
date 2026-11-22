"""MODEL 3: block-bootstrap weather generator (non-parametric, probabilistic).

Keep the linear trend, but instead of assuming a distribution for the residuals, resample
WHOLE HISTORICAL YEARS: one random year's residuals for every season and every variable at
once. That preserves real-world structure the AR model ignores, for example "a dry Kharif
tends to be a hot Kharif" or "humidity falls when rainfall falls".

Sample for target year Y = trend(Y) + residual vector of a randomly drawn historical year.
"""
from __future__ import annotations

import numpy as np

from ..registry import WEATHER_MODELS
from .forecaster import SeasonalForecaster, bounded, fit_trends


@WEATHER_MODELS.register("bootstrap")
class BlockBootstrap(SeasonalForecaster):
    probabilistic = True

    def fit(self, ctx):
        self.trends = fit_trends(ctx, self.history_years)
        if not self.trends:
            raise ValueError("Not enough yearly history per season to fit the weather model.")
        self.keys = list(self.trends)
        self.res_years = sorted({int(y) for t in self.trends.values() for y in t.years})
        pos = {y: i for i, y in enumerate(self.res_years)}
        # rows = historical years, columns = (season, var); a missing value gets residual 0
        self.R = np.zeros((len(self.res_years), len(self.keys)))
        for j, key in enumerate(self.keys):
            t = self.trends[key]
            for y, e in zip(t.years, t.resid):
                self.R[pos[int(y)], j] = e
        return self

    def predict_season(self, season, var, year):
        t = self.trends.get((season, var))
        if t is None:
            return np.nan
        return float(bounded(var, t, t.at(year)))   # centre of the ensemble = the trend

    def simulate(self, years, n, rng):
        out = {}
        for y in years:
            draw = rng.integers(0, len(self.res_years), n)    # one historical year per sample
            for j, (season, var) in enumerate(self.keys):
                t = self.trends[(season, var)]
                out[(season, var, y)] = bounded(var, t, t.at(y) + self.R[draw, j])
        return out
