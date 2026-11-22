"""MODEL 1 (baseline): linear trend per season and variable. Deterministic."""
from __future__ import annotations

import numpy as np

from ..registry import WEATHER_MODELS
from .forecaster import SeasonalForecaster, fit_trends


@WEATHER_MODELS.register("linear_trend")
class LinearTrend(SeasonalForecaster):
    """value(year) = slope * year + intercept, fitted on the last `history_years` of each
    (season, variable) series and clipped to the observed min/max so it cannot run away."""

    def fit(self, ctx):
        self.trends = fit_trends(ctx, self.history_years)
        if not self.trends:
            raise ValueError("Not enough yearly history per season to fit the weather model.")
        self.keys = list(self.trends)
        return self

    def predict_season(self, season, var, year):
        t = self.trends.get((season, var))
        if t is None:
            return np.nan
        return float(np.clip(t.at(year), t.lo, t.hi))
