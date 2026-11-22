"""MODEL 2: trend + AR(1) residuals, probabilistic.

Each (season, variable) series is split into a linear trend and the residual around it.
The residual is modelled as AR(1): e_t = phi * e_(t-1) + noise. Starting from the last
observed residual it is simulated forward to the target year, so

  * the CENTRAL forecast is trend + phi^gap * last_residual  (persistence fades with distance),
  * the ENSEMBLE spreads out to the historical variability when the gap is long.

Variables are simulated independently of each other (see bootstrap.py for a model that
keeps them correlated).
"""
from __future__ import annotations

import numpy as np

from ..registry import WEATHER_MODELS
from .forecaster import SeasonalForecaster, bounded, fit_trends


@WEATHER_MODELS.register("ar_trend")
class ARTrend(SeasonalForecaster):
    probabilistic = True

    def fit(self, ctx):
        self.trends = fit_trends(ctx, self.history_years)
        if not self.trends:
            raise ValueError("Not enough yearly history per season to fit the weather model.")
        self.keys = list(self.trends)
        self.ar = {}
        for key, t in self.trends.items():
            e, yrs = t.resid, t.years
            idx = np.where(np.diff(yrs) == 1)[0]            # consecutive-year pairs only
            phi = 0.0
            if len(idx) >= 5:
                a, b = e[idx], e[idx + 1]
                if a.std() > 1e-12 and b.std() > 1e-12:
                    phi = float(np.clip(np.corrcoef(a, b)[0, 1], -0.5, 0.9))
            n = len(e)
            sd = float(np.sqrt(np.sum(e ** 2) / (n - 2))) if n > 2 else 0.0
            self.ar[key] = {"phi": phi, "sd": sd, "last_year": int(yrs[-1]), "last_resid": float(e[-1])}
        return self

    def predict_season(self, season, var, year):
        key = (season, var)
        t = self.trends.get(key)
        if t is None:
            return np.nan
        a = self.ar[key]
        gap = year - a["last_year"]
        val = t.at(year) + (a["phi"] ** gap * a["last_resid"] if gap > 0 else 0.0)
        return float(bounded(var, t, val))

    def simulate(self, years, n, rng):
        out = {}
        for key, t in self.trends.items():
            season, var = key
            a = self.ar[key]
            innov_sd = a["sd"] * np.sqrt(max(1 - a["phi"] ** 2, 0.0))
            max_gap = max((y - a["last_year"] for y in years), default=0)
            path, e = {}, np.full(n, a["last_resid"])
            for g in range(1, max(max_gap, 0) + 1):
                e = a["phi"] * e + rng.normal(0, innov_sd, n)
                path[g] = e
            for y in years:
                g = y - a["last_year"]
                resid = path[g] if g >= 1 else rng.normal(0, a["sd"], n)
                out[(season, var, y)] = bounded(var, t, t.at(y) + resid)
        return out
