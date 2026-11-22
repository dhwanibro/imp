"""SCORER 1 (baseline): rule-based water validation + temperature / humidity / wind suitability."""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..config import SEASON_SOW
from ..crops import crop_stats
from ..registry import SCORERS
from .scorer import CropScorer, ScoringContext


def _trapezoid(x, a, b, c, d):
    """1 inside [b, c], ramps to 0 at a and d, 0 outside [a, d]."""
    x = np.asarray(x, dtype=float)
    up = np.clip((x - a) / max(b - a, 1e-9), 0, 1)
    down = np.clip((d - x) / max(d - c, 1e-9), 0, 1)
    return np.minimum(up, down)


@SCORERS.register("rule_based")
class RuleBasedScorer(CropScorer):
    EFFECTIVE_RAIN = 0.8      # share of rainfall that actually reaches the crop
    WATER_OK_RATIO = 0.85     # supply/need needed to pass the water rule
    TEMP_OK = 0.4             # min temperature suitability to be feasible
    YIELD_WEIGHT = 0.3        # how much the historical yield prior nudges the ranking

    def fit(self, ctx: ScoringContext):
        self.crops = ctx.crops.to_dict("records")
        self.irrigation_mm = ctx.irrigation_mm
        self.prior, self.seen_d, self.seen_s = crop_stats(ctx.df, ctx.crops, ctx.state, ctx.district)
        return self

    def water_check(self, need_mm: float, rain_mm: float):
        supply = self.EFFECTIVE_RAIN * rain_mm + self.irrigation_mm
        ratio = supply / need_mm
        score = min(ratio, 1.0) if ratio <= 1.5 else 1.5 / ratio   # mild waterlogging penalty
        return ratio >= self.WATER_OK_RATIO, ratio, score

    def seen_factor(self, crop: str, sow_month: int):
        seasons = [s for s, ms in SEASON_SOW.items() if sow_month in ms]
        if any(s in self.seen_d.get(crop, ()) for s in seasons):
            return 1.0, "district"
        if any(s in self.seen_s.get(crop, ()) for s in seasons):
            return 0.85, "state"
        return (0.5, "none") if (self.seen_d or self.seen_s) else (1.0, "n/a")

    def evaluate(self, forecast: pd.DataFrame) -> pd.DataFrame:
        n = len(forecast)
        nan = np.full(n, np.nan)
        temp = forecast["temp_c"].to_numpy(float)
        rain = forecast["rain_mm"].to_numpy(float)
        hum = forecast["humidity_pct"].to_numpy(float) if "humidity_pct" in forecast else nan
        wind = forecast["wind_speed"].to_numpy(float) if "wind_speed" in forecast else nan
        months = forecast["month_num"].to_numpy(int)
        dates = forecast["date"].tolist()
        has_h, has_w = not np.isnan(hum).all(), not np.isnan(wind).all()

        rows = []
        for c in self.crops:
            L = int(c["season_months"])
            for i in range(n - L + 1):
                sl = slice(i, i + L)
                t_score = float(_trapezoid(temp[sl], c["temp_abs_min"], c["temp_opt_min"],
                                           c["temp_opt_max"], c["temp_abs_max"]).mean())
                rain_sum = float(rain[sl].sum())
                water_ok, ratio, w_score = self.water_check(c["water_need_mm"], rain_sum)

                h_factor, mean_h = 1.0, np.nan
                if has_h:
                    mean_h = float(np.nanmean(hum[sl]))
                    h = float(_trapezoid(hum[sl], c["hum_opt_min"] - 25, c["hum_opt_min"],
                                         c["hum_opt_max"], c["hum_opt_max"] + 25).mean())
                    h_factor = 0.5 + 0.5 * h
                wind_factor, mean_w = 1.0, np.nan
                if has_w:
                    mean_w = float(np.nanmean(wind[sl]))
                    wind_factor = 1.0 if mean_w <= c["wind_max"] else max(0.5, c["wind_max"] / mean_w)

                seen_f, seen_in = self.seen_factor(c["crop"], int(months[i]))
                prior = self.prior.get(c["crop"], 0.5)
                core = t_score * w_score * h_factor * wind_factor * seen_f
                score = core * ((1 - self.YIELD_WEIGHT) + self.YIELD_WEIGHT * prior)
                rows.append({
                    "crop": c["crop"], "sow": dates[i], "harvest": dates[i + L - 1],
                    "sow_month": int(months[i]), "window_months": L,
                    "season_rain_mm": round(rain_sum, 1), "water_need_mm": c["water_need_mm"],
                    "water_ratio": round(ratio, 2), "water_ok": bool(water_ok),
                    "temp_score": round(t_score, 3), "humid_factor": round(h_factor, 2),
                    "mean_temp_c": float(temp[sl].mean()), "mean_humidity": mean_h, "mean_wind": mean_w,
                    "grown_in": seen_in, "yield_prior": round(prior, 2),
                    "rule_core": core, "score": round(score, 3),
                    "feasible": bool(water_ok and t_score >= self.TEMP_OK),
                })
        cols = ["crop", "sow", "harvest", "sow_month", "window_months", "season_rain_mm",
                "water_need_mm", "water_ratio", "water_ok", "temp_score", "humid_factor",
                "mean_temp_c", "mean_humidity", "mean_wind", "grown_in", "yield_prior",
                "rule_core", "score", "feasible"]
        return (pd.DataFrame(rows, columns=cols)
                .sort_values("score", ascending=False).reset_index(drop=True))
