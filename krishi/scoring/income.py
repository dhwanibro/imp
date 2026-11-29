"""SCORER 5: income per hectare at MSP, on top of the FAO-56 water balance.

The `economic` scorer compares MSP with C2 cost per QUINTAL, which ignores yield and water stress.
This one works per HECTARE and lets water stress cut the harvest:

    Y_norm      the crop's normal yield in this district (q/ha): district history, else state,
                else national (production / area in the dataset, assumed tonnes and hectares)
    rel_yield   from the FAO-56 balance (1 = no water stress)                 [FAO33]
    revenue     MSP x Y_norm x rel_yield                     (Rs/ha, if sold at MSP)
    cost        C2 x Y_norm                                  (Rs/ha; cost is incurred whatever the harvest)
    income      revenue - cost                               (Rs/ha, net over full cost C2)

    margin_adj  = (MSP / C2) x rel_yield - 1                 (unit-free; = income / cost)
    econ        = clip(margin_adj / FULL_MARGIN, 0, 1)
    score       = fao56_score x ((1 - ECON_WEIGHT) + ECON_WEIGHT x econ)

Aggregated over weather futures, income gives an expected Rs/ha and a bad-year (10th percentile)
Rs/ha, which the land allocator (krishi/allocate.py) optimises over.

Limits: C2 per quintal is CACP's all-India figure, so cost per hectare is approximate; MSP is a
floor price that is only procured at scale for some crops; crops without MSP (Potato, Onion, and
rabi crops until the sheet has them) get no income figure and a neutral economic score.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..crops import crop_key_map
from ..msp import MissingMSPError
from ..registry import SCORERS
from .fao56 import FAO56Scorer
from .scorer import ScoringContext

T_HA_TO_Q_HA = 10.0


def normal_yields(ctx: ScoringContext, crops: pd.DataFrame) -> dict:
    """crop -> (yield q/ha, level used: district/state/national)."""
    df = ctx.df
    if not {"area", "production", "crop"} <= set(df.columns):
        return {}
    d = df.assign(key=df["crop"].map(crop_key_map(df, ctx.crops))).dropna(subset=["key"])
    d = d[(d["area"] > 0) & (d["production"] > 0)]
    recent = d[d["year"] >= d["year"].max() - 9]                      # last 10 years
    out = {}
    levels = [("district", recent[(recent["state"] == ctx.state) & (recent["district"] == ctx.district)]),
              ("state", recent[recent["state"] == ctx.state]), ("national", recent)]
    for crop in crops["crop"]:
        for name, sub in levels:
            s = sub[sub["key"] == crop]
            if len(s) >= 2:
                y = s["production"].sum() / s["area"].sum() * T_HA_TO_Q_HA
                if np.isfinite(y) and y > 0:
                    out[crop] = (float(y), name)
                    break
    return out


@SCORERS.register("income")
class IncomeScorer(FAO56Scorer):
    ECON_WEIGHT = 0.4
    FULL_MARGIN = 0.30

    def fit(self, ctx: ScoringContext):
        if ctx.msp is None or ctx.msp.empty:
            raise MissingMSPError("The 'income' scorer needs the MSP datasheet ('IMP MSP Datasheet.xlsx').")
        super().fit(ctx)
        self.msp = ctx.msp
        self.yields = normal_yields(ctx, self.table)
        econ = (self.msp["margin_c2"] / self.FULL_MARGIN).clip(0, 1)
        self.neutral = float(econ.median())
        return self

    def evaluate(self, forecast: pd.DataFrame) -> pd.DataFrame:
        t = super().evaluate(forecast)
        if t.empty:
            return t
        m = self.msp.reindex(t["crop"])
        msp, c2 = m["msp_rs_q"].to_numpy(float), m["c2_rs_q"].to_numpy(float)
        known = ~np.isnan(msp) & ~np.isnan(c2)
        rel = t["rel_yield"].to_numpy(float)
        y = np.array([self.yields.get(c, (np.nan, ""))[0] for c in t["crop"]])
        with np.errstate(invalid="ignore", divide="ignore"):
            margin_adj = msp / c2 * rel - 1
            income = (msp * rel - c2) * y
        econ = np.where(known, np.clip(margin_adj / self.FULL_MARGIN, 0, 1), self.neutral)
        t["msp_known"] = known
        t["msp_rs_q"] = msp
        t["margin_pct"] = np.round((msp / c2 - 1) * 100, 1)
        t["yield_q_ha"] = np.round(y, 1)
        t["yield_level"] = [self.yields.get(c, (0, "none"))[1] for c in t["crop"]]
        t["income_rs_ha"] = np.round(income, 0)
        t["score"] = np.round(t["score"] * ((1 - self.ECON_WEIGHT) + self.ECON_WEIGHT * econ), 3)
        return t.sort_values("score", ascending=False).reset_index(drop=True)
