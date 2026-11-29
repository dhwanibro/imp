"""Turn many scored forecast samples into probabilities and a risk-aware ranking.

For every (crop, sowing month) across all forecast samples:

    p_feasible = share of samples in which the water + temperature rules pass
    exp_score  = mean of (score if feasible else 0)    <- the ranking value
    score_p10  = 10th percentile of the same quantity  <- a "bad year" score

With a deterministic weather model there is one sample, so p_feasible is 0 or 1 and
exp_score equals the plain score of feasible options (identical to the baseline behaviour).
"""
from __future__ import annotations

import pandas as pd


def aggregate(tables: list) -> pd.DataFrame:
    big = pd.concat(tables, ignore_index=True)
    big["eff"] = big["score"] * big["feasible"].astype(float)
    # economic columns exist only when the economic scorer produced the tables
    extra = {c: (c, "first") for c in ("msp_known", "msp_rs_q", "margin_pct", "ky", "yield_q_ha",
                                         "yield_level", "et0_source") if c in big}
    # FAO-56 / income scorers: averaged across futures
    extra.update({c: (c, "mean") for c in ("etc_mm", "peff_mm", "irr_mm", "eta_ratio", "rel_yield",
                                            "income_rs_ha") if c in big})
    g = big.groupby(["crop", "sow"], sort=False)
    out = g.agg(
        harvest=("harvest", "first"),
        season_rain_mm=("season_rain_mm", "mean"),
        water_need_mm=("water_need_mm", "first"),
        p_water_ok=("water_ok", "mean"),
        p_feasible=("feasible", "mean"),
        temp_score=("temp_score", "mean"),
        grown_in=("grown_in", "first"),
        yield_prior=("yield_prior", "mean"),
        **extra,
        exp_score=("eff", "mean"),
    )
    out["score_p10"] = g["eff"].quantile(0.1)
    if "income_rs_ha" in big:
        out["income_p10"] = g["income_rs_ha"].quantile(0.1).round(0)
        out["income_rs_ha"] = out["income_rs_ha"].round(0)
    if "etc_mm" in out:
        out["water_need_mm"] = out["etc_mm"].round(0)          # FAO-56: demand varies with the weather
    for c in ("etc_mm", "peff_mm", "irr_mm"):
        if c in out:
            out[c] = out[c].round(1)
    for c in ("eta_ratio", "rel_yield"):
        if c in out:
            out[c] = out[c].round(3)
    out = out.reset_index().sort_values("exp_score", ascending=False).reset_index(drop=True)
    num = ["season_rain_mm", "p_water_ok", "p_feasible", "temp_score", "yield_prior", "exp_score", "score_p10"]
    out[num] = out[num].round(3)
    return out


def best_option(agg: pd.DataFrame, min_prob: float = 0.5):
    """Top option whose feasibility probability is at least min_prob.
    Returns (row, ok); ok is False when nothing reached the threshold (row is then the top overall)."""
    ok = agg[agg["p_feasible"] >= min_prob]
    return (ok if len(ok) else agg).iloc[0], bool(len(ok))


def best_per_month(agg: pd.DataFrame, min_prob: float = 0.5) -> pd.DataFrame:
    ok = agg[agg["p_feasible"] >= min_prob]
    return ok.drop_duplicates("sow").sort_values("sow")
