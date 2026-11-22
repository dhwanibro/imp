"""SCORER 3: economic ranking anchored on MSP, on top of the rule-based feasibility filter.

Two stages, as in the project brief:

  1. Biological feasibility (hard rules, unchanged): water + temperature, via the base scorer.
  2. Economic ranking: among the options, favour crops whose announced MSP sits well above
     their projected full cost of cultivation (C2).

    margin_c2  = MSP / C2 - 1                      (per quintal, unit-free)
    econ_score = clip(margin_c2 / FULL_MARGIN, 0, 1)
    score      = base_score * ((1 - ECON_WEIGHT) + ECON_WEIGHT * econ_score)

`feasible` is never touched: the MSP stage only re-ranks. Crops without an MSP row (Wheat, Gram,
Mustard until rabi rows are added to the sheet; Potato, Onion never) get the MEDIAN econ_score of
the priced crops, i.e. neither a bonus nor a penalty, and are flagged msp_known = False.

Limits: this is a per-quintal margin. It ignores yield (q/ha), so it is not rupees per hectare,
and MSP is a floor price that only some crops are procured at in practice.

The base scorer is a parameter, so the same stage can sit on top of the ML scorer:
EconomicScorer(base="ml_yield").
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from ..msp import MissingMSPError
from ..registry import SCORERS
from .scorer import CropScorer, ScoringContext


@SCORERS.register("economic")
class EconomicScorer(CropScorer):
    ECON_WEIGHT = 0.4     # how much the economic index moves the score (0 = ignore MSP)
    FULL_MARGIN = 0.30    # an MSP 30% above C2 cost counts as the best possible margin

    def __init__(self, base: str = "rule_based"):
        self.base_name = base

    def fit(self, ctx: ScoringContext):
        if ctx.msp is None or ctx.msp.empty:
            raise MissingMSPError(
                "The 'economic' scorer needs the MSP datasheet: keep 'IMP MSP Datasheet.xlsx' in "
                "the imp/ folder or pass --msp-file.")
        self.base = SCORERS.create(self.base_name).fit(ctx)
        msp = ctx.msp
        econ = (msp["margin_c2"] / self.FULL_MARGIN).clip(0, 1)
        self.neutral = float(econ.median())
        self.table = pd.DataFrame({
            "msp_rs_q": msp["msp_rs_q"],
            "c2_rs_q": msp["c2_rs_q"],
            "margin_pct": (msp["margin_c2"] * 100).round(1),
            "econ_score": econ.round(3),
        })
        return self

    def evaluate(self, forecast: pd.DataFrame) -> pd.DataFrame:
        t = self.base.evaluate(forecast).copy()
        if t.empty:
            return t
        info = self.table.reindex(t["crop"])
        known = info["econ_score"].notna().to_numpy()
        econ = info["econ_score"].fillna(self.neutral).to_numpy(float)
        t["msp_known"] = known
        t["msp_rs_q"] = info["msp_rs_q"].to_numpy()
        t["c2_rs_q"] = info["c2_rs_q"].to_numpy()
        t["margin_pct"] = info["margin_pct"].to_numpy()
        t["econ_score"] = np.round(econ, 3)
        t["score"] = np.round(t["score"] * ((1 - self.ECON_WEIGHT) + self.ECON_WEIGHT * econ), 3)
        return t.sort_values("score", ascending=False).reset_index(drop=True)
