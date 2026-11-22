"""SCORER 2: hybrid. Rule-based validation + a gradient-boosting yield model trained on the data.

Why hybrid: the rules (water, temperature) are the hard, explainable validation, as required.
But the fake ideal-condition table knows nothing about how crops actually performed. So we
also train a model on the district-level history:

    relative_yield = (production / area) / national mean yield of that crop

    features: temperature, precipitation, humidity, wind_speed (the weather of that
              season), N, P, K, soil type, season, crop

At recommendation time the forecast weather of every candidate growing window is fed into
that model (with the district's typical soil and N/P/K) to predict how well the crop should
do. The prediction replaces the plain historical yield prior:

    score = rule_core * (0.4 + 0.6 * ml_score)         ml_score = clip(predicted_rel_yield / 2, 0, 1)

`feasible` stays the rule-based water + temperature check.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.metrics import mean_absolute_error, r2_score

from ..config import SEASON_MONTHS
from ..crops import crop_key_map, pick_season
from ..registry import SCORERS
from ..units import monthly_to_precip
from .rule_based import RuleBasedScorer
from .scorer import CropScorer, ScoringContext

NUMERIC = ["temperature", "precipitation", "humidity", "wind_speed", "N", "P", "K"]
CATEGORICAL = ["season_code", "crop_code", "soil_code"]


@SCORERS.register("ml_yield")
class MLYieldScorer(CropScorer):
    ML_WEIGHT = 0.6
    MAX_TRAIN_ROWS = 200_000

    def _new_model(self):
        mask = [f in CATEGORICAL for f in self.features]
        return HistGradientBoostingRegressor(
            max_iter=200, learning_rate=0.08, max_leaf_nodes=31,
            categorical_features=mask, random_state=0)

    def _frame(self, ctx: ScoringContext) -> pd.DataFrame:
        df = ctx.df
        if "crop" not in df or not {"area", "production"} <= set(df.columns):
            raise ValueError("ml_yield needs crop, area and production columns in the dataset.")
        d = df.assign(crop_key=df["crop"].map(crop_key_map(df, ctx.crops))).dropna(subset=["crop_key"])
        d = d[(d["area"] > 0) & d["production"].notna() & (d["production"] >= 0)].copy()
        g = d.groupby("crop_key")[["production", "area"]].sum()
        nat = (g["production"] / g["area"]).to_dict()
        d["rel"] = (d["production"] / d["area"]) / d["crop_key"].map(nat)
        d = d[np.isfinite(d["rel"])].copy()
        d["rel"] = d["rel"].clip(0, d["rel"].quantile(0.99))       # outlier guard

        self.crop_codes = {c: i for i, c in enumerate(ctx.crops["crop"])}
        self.season_codes = {s: i for i, s in enumerate(SEASON_MONTHS)}
        d["crop_code"] = d["crop_key"].map(self.crop_codes)
        d["season_code"] = d["season"].map(self.season_codes)
        self.soil_codes = {}
        if "soil_type" in d:
            types = sorted(d["soil_type"].dropna().unique())
            if 0 < len(types) < 200:
                self.soil_codes = {s: i for i, s in enumerate(types)}
                d["soil_code"] = d["soil_type"].map(self.soil_codes)
        self.features = ([f for f in NUMERIC if f in d] + ["season_code", "crop_code"]
                         + (["soil_code"] if self.soil_codes else []))
        return d

    def fit(self, ctx: ScoringContext):
        self.rule = RuleBasedScorer().fit(ctx)
        self.mode = ctx.precip_mode
        d = self._frame(ctx)
        print(f"Training ml_yield model on {len(d):,} rows, features: {self.features}")

        # time-based holdout: train on older years, test on the last 3
        self.metrics = {}
        years = sorted(d["year"].unique())
        if len(years) >= 8:
            cut = years[-3]
            tr, te = d[d["year"] < cut], d[d["year"] >= cut]
            if len(tr) > self.MAX_TRAIN_ROWS:
                tr = tr.sample(self.MAX_TRAIN_ROWS, random_state=0)
            m = self._new_model().fit(tr[self.features].to_numpy(float), tr["rel"])
            pred = m.predict(te[self.features].to_numpy(float))
            self.metrics = {
                "holdout_r2": float(r2_score(te["rel"], pred)),
                "holdout_mae": float(mean_absolute_error(te["rel"], pred)),
                "baseline_mae": float(np.abs(te["rel"] - 1.0).mean()),   # "always the national mean"
            }
        full = d.sample(self.MAX_TRAIN_ROWS, random_state=0) if len(d) > self.MAX_TRAIN_ROWS else d
        self.model = self._new_model().fit(full[self.features].to_numpy(float), full["rel"])

        # the district's typical soil / nutrients, used for every candidate at inference time
        dist = d[(d["state"] == ctx.state) & (d["district"] == ctx.district)]
        self.soil_code = np.nan
        if self.soil_codes and "soil_type" in dist and dist["soil_type"].notna().any():
            self.soil_code = float(self.soil_codes[dist["soil_type"].mode().iloc[0]])
        self.npk = {k: (float(dist[k].mean()) if k in dist else np.nan) for k in ("N", "P", "K")}
        return self

    def evaluate(self, forecast: pd.DataFrame) -> pd.DataFrame:
        t = self.rule.evaluate(forecast)
        if t.empty:
            return t
        X = []
        for r in t.itertuples(index=False):
            seen = self.rule.seen_d.get(r.crop, set()) | self.rule.seen_s.get(r.crop, set())
            season = pick_season(r.sow_month, seen)
            feats = {
                "temperature": r.mean_temp_c,
                "precipitation": monthly_to_precip(r.season_rain_mm / r.window_months, season, self.mode),
                "humidity": r.mean_humidity, "wind_speed": r.mean_wind,
                "N": self.npk["N"], "P": self.npk["P"], "K": self.npk["K"],
                "season_code": self.season_codes.get(season, np.nan),
                "crop_code": self.crop_codes[r.crop],
                "soil_code": self.soil_code,
            }
            X.append([feats.get(f, np.nan) for f in self.features])
        pred = self.model.predict(np.array(X, dtype=float))
        ml_score = np.clip(pred / 2, 0, 1)

        t = t.copy()
        t["ml_yield_rel"] = np.round(pred, 2)
        t["yield_prior"] = np.round(ml_score, 2)
        t["score"] = np.round(t["rule_core"] * ((1 - self.ML_WEIGHT) + self.ML_WEIGHT * ml_score), 3)
        return t.sort_values("score", ascending=False).reset_index(drop=True)
