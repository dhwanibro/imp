"""SCORER 4: FAO-56 crop water balance with FAO-33 yield response (sourced parameters).

Replaces the rule-based water check ("0.8 x rain + irrigation >= 0.85 x a fixed water need") with
the standard FAO method, month by month over the crop's growing window:

    ET0_m   reference evapotranspiration (mm/day). Blaney-Criddle from forecast temperature and
            latitude [FAO24], or MEASURED satellite ET0 where a pilot district provides it.
    Kc_m    FAO-56 crop coefficient for the growth stages falling in that month (krishi/agronomy.py)
    ETc_m = Kc_m x ET0_m x days                    crop water demand (+ percolation for rice)
    Peff_m  USDA-SCS effective rainfall from forecast rain
    soil    a bucket of TAW mm carries surplus rain to the next month (starts half full)
    irr_m   irrigation applied to cover any shortfall, until the season's irrigation budget is used
    ETa_m = min(ETc_m, soil + Peff_m + irr_m)      water the crop actually gets

    relative yield  Ya/Ym = 1 - Ky x (1 - sum ETa / sum ETc)          [FAO33]
    water_ok        sum ETa / sum ETc >= ETA_OK
    score           temperature x relative_yield x humidity x wind x local_history x yield_prior
    feasible        water_ok AND temperature >= TEMP_OK                 (same hard rules as before)

Outputs per option, on top of the usual columns: etc_mm, peff_mm, irr_mm (irrigation actually
needed), eta_ratio, rel_yield, et0_source ("satellite" / "blaney-criddle" / "mixed").
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .. import agronomy as A
from ..registry import SCORERS
from .rule_based import RuleBasedScorer, _trapezoid
from .scorer import ScoringContext

DAYS = 30.4


@SCORERS.register("fao56")
class FAO56Scorer(RuleBasedScorer):
    ETA_OK = 0.75         # crop must get >= 75% of its water demand to pass the water rule
    TAW_MM = 100.0        # root-zone water the soil can hold between months
    TEMP_OK = 0.4
    YIELD_WEIGHT = 0.3
    water_model = "fao56"

    def fit(self, ctx: ScoringContext):
        super().fit(ctx)
        self.table = A.crop_table()
        self.crops = self.table.to_dict("records")
        self.lat = A.latitude(ctx.state, ctx.district)
        self.et0_obs = {}                       # month -> measured ET0 mm/day (pilot districts)
        from .. import pilot as P
        p = P.get(ctx.state, ctx.district)
        if p:
            self.et0_obs = p.et0_by_month()
        return self

    def et0(self, temp: np.ndarray, months: np.ndarray):
        est = np.array([A.et0_blaney_criddle(t, int(m), self.lat) for t, m in zip(temp, months)], float)
        obs = np.array([self.et0_obs.get(int(m), np.nan) for m in months], float)
        has = ~np.isnan(obs)
        return np.where(has, obs, est), has

    def balance(self, crop: dict, et0_d: np.ndarray, rain: np.ndarray):
        """Monthly FAO-56 balance for one window. Returns totals."""
        L = len(et0_d)
        kc = A.monthly_kc(crop["crop"], L)
        days = crop["season_days"] / L
        etc = kc * et0_d * days
        if crop["crop"] == "Rice":
            etc = etc + A.RICE_PERCOLATION_MM_DAY * days
        peff = A.effective_rain(rain)
        soil, budget = self.TAW_MM / 2, float(self.irrigation_mm)
        eta = irr = 0.0
        for m in range(L):
            avail = soil + peff[m]
            need = max(0.0, etc[m] - avail)
            give = min(need, budget)
            budget -= give
            irr += give
            got = min(etc[m], avail + give)
            eta += got
            soil = min(self.TAW_MM, avail + give - got)
        tot = float(etc.sum())
        ratio = eta / tot if tot > 0 else 1.0
        rel = max(0.0, 1 - crop["ky"] * (1 - ratio))
        return tot, float(peff.sum()), irr, ratio, rel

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
        et0_all, obs_all = self.et0(temp, months)

        rows = []
        for c in self.crops:
            L = int(c["season_months"])
            for i in range(n - L + 1):
                sl = slice(i, i + L)
                t_score = float(_trapezoid(temp[sl], c["temp_abs_min"], c["temp_opt_min"],
                                           c["temp_opt_max"], c["temp_abs_max"]).mean())
                etc, peff, irr, ratio, rel = self.balance(c, et0_all[sl], rain[sl])
                water_ok = ratio >= self.ETA_OK
                h_factor = 1.0
                if has_h:
                    h = float(_trapezoid(hum[sl], c["hum_opt_min"] - 25, c["hum_opt_min"],
                                         c["hum_opt_max"], c["hum_opt_max"] + 25).mean())
                    h_factor = 0.5 + 0.5 * h
                wind_factor = 1.0
                if has_w:
                    mw = float(np.nanmean(wind[sl]))
                    wind_factor = 1.0 if mw <= c["wind_max"] else max(0.5, c["wind_max"] / mw)
                seen_f, seen_in = self.seen_factor(c["crop"], int(months[i]))
                prior = self.prior.get(c["crop"], 0.5)
                core = t_score * rel * h_factor * wind_factor * seen_f
                score = core * ((1 - self.YIELD_WEIGHT) + self.YIELD_WEIGHT * prior)
                obs = obs_all[sl]
                rows.append({
                    "crop": c["crop"], "sow": dates[i], "harvest": dates[i + L - 1],
                    "sow_month": int(months[i]), "window_months": L,
                    "season_rain_mm": round(float(rain[sl].sum()), 1), "water_need_mm": round(etc),
                    "etc_mm": round(etc, 1), "peff_mm": round(peff, 1), "irr_mm": round(irr, 1),
                    "eta_ratio": round(ratio, 3), "rel_yield": round(rel, 3), "ky": c["ky"],
                    "et0_source": "satellite" if obs.all() else "mixed" if obs.any() else "blaney-criddle",
                    "water_ok": bool(water_ok), "temp_score": round(t_score, 3),
                    "humid_factor": round(h_factor, 2), "grown_in": seen_in, "yield_prior": round(prior, 2),
                    "rule_core": core, "score": round(score, 3),
                    "feasible": bool(water_ok and t_score >= self.TEMP_OK),
                })
        return pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)
