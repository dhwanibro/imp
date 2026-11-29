"""Land allocation optimiser: how should a district's land be split across crops?

The proposal's applied-maths step. A linear programme (scipy HiGHS) chooses hectares x_c per crop
to maximise risk-adjusted income, starting from what is grown today:

    maximise    sum_c  v_c x_c
                v_c = (1 - RISK) x expected income + RISK x bad-year (p10) income     (Rs/ha)
    subject to  sum_c x_c                <= free land  (current area of these crops + usable fallow)
                sum_c irr_c x_c          <= (1 + water_change) x today's irrigation use
                (1 - max_drop) cur_c <= x_c <= cur_c + max_gain x total land          (gradual change)
                sum_pulses x_c           >= pulse_min x total land                    (nutrition floor)

Income and irrigation (irr_c, mm/season) per crop come from the `income` scorer's best feasible
sowing month (FAO-56 balance at MSP). Crops without an MSP or without a feasible option this season
are held at today's area. The "water vs today" constraint is the sustainability rule: reallocate
for more income per drop, not more drops (cf. NITI Aayog CWMI on groundwater).

Shadow prices from the solver say what one more hectare of land, or 1,000 m3 more irrigation
water, would be worth: which constraint is actually holding the district back.

Limits: linear (no price fall as supply rises; the max_gain bound stands in for that until mandi
arrivals data is added); one season at a time; MSP prices.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from .crops import crop_key_map

PULSES = {"Gram", "Tur", "Moong", "Urad"}
HAMM_TO_MCM = 10 / 1e6            # 1 ha x 1 mm = 10 m3; result in million m3


@dataclass
class AllocParams:
    max_gain: float = 0.10        # a crop may gain at most this share of total land
    max_drop: float = 0.50        # and lose at most this share of its own area
    water_change: float = 0.0     # irrigation water allowed vs today (0 = no more than today)
    pulse_min: float = 0.0        # minimum pulses share of total land
    risk: float = 0.3             # weight on the bad-year income (0 = risk-neutral)
    fallow_usable: float = 0.5    # share of fallow land that can be brought into use


def season_of(month: int) -> list[str]:
    if month in (10, 11, 12, 1, 2):
        return ["rabi", "winter"]
    if month in (5, 6, 7, 8, 9):
        return ["kharif", "autumn"]
    return ["summer"]


def current_land_from_data(df: pd.DataFrame, crops: pd.DataFrame, state: str, district: str, month: int):
    """Hectares per model crop in the district's latest recorded year for the season of `month`."""
    d = df[(df["state"] == state) & (df["district"] == district) & df["season"].isin(season_of(month))]
    if d.empty or "area" not in d:
        return {}, None
    year = int(d["year"].max())
    d = d[d["year"] == year].assign(key=lambda x: x["crop"].map(crop_key_map(df, crops)))
    land = d.dropna(subset=["key"]).groupby("key")["area"].sum()
    return {k: float(v) for k, v in land.items() if v > 0}, year


def best_options(agg: pd.DataFrame, min_prob: float, risk: float) -> pd.DataFrame:
    a = agg[(agg["p_feasible"] >= min_prob) & agg["income_rs_ha"].notna()].copy()
    if a.empty:
        return a
    a["value"] = (1 - risk) * a["income_rs_ha"] + risk * a["income_p10"].fillna(a["income_rs_ha"])
    return a.sort_values("value", ascending=False).drop_duplicates("crop").set_index("crop")


def allocate(agg: pd.DataFrame, current: dict, fallow_ha: float = 0.0, params: AllocParams | None = None,
             min_prob: float = 0.5) -> dict:
    p = params or AllocParams()
    if "income_rs_ha" not in agg:
        return {"ok": False, "reason": "Land allocation needs the 'income' scorer (income per hectare)."}
    opts = best_options(agg, min_prob, p.risk)
    usable = p.fallow_usable * fallow_ha
    total = sum(current.values()) + usable
    if total <= 0:
        return {"ok": False, "reason": "No current crop area is recorded for this district and season."}

    var = [c for c in opts.index]
    fixed = {c: a for c, a in current.items() if c not in opts.index}       # unpriced / infeasible now
    free = total - sum(fixed.values())
    n = len(var)
    if n == 0:
        return {"ok": False, "reason": "No crop has both a feasible option and an MSP this season."}

    # irrigation of crops held fixed (their best option, feasible or not) counts in today's water use
    anyopt = agg.sort_values("exp_score", ascending=False).drop_duplicates("crop").set_index("crop")
    def why(c):
        if c not in anyopt.index:
            return "not modelled this season"
        o = anyopt.loc[c]
        if "msp_known" in anyopt and not bool(o["msp_known"]):
            return "no MSP in the sheet"
        if pd.isna(o.get("yield_q_ha")):
            return "no yield record for an income estimate"
        return f"no sowing month feasible in >= {min_prob:.0%} of futures"
    fixed_irr = {c: float(anyopt.loc[c, "irr_mm"]) if c in anyopt.index and pd.notna(anyopt.loc[c, "irr_mm"]) else 0.0
                 for c in fixed}
    w_fixed = sum(fixed_irr[c] * a for c, a in fixed.items())

    v = opts.loc[var, "value"].to_numpy(float)
    irr = opts.loc[var, "irr_mm"].fillna(0).to_numpy(float)
    cur = np.array([current.get(c, 0.0) for c in var])
    lo = (1 - p.max_drop) * cur
    hi = cur + p.max_gain * total
    A, b, names = [np.ones(n)], [free], ["land"]
    w0 = float((irr * cur).sum()) + w_fixed
    if w0 > 0:
        A.append(irr); b.append((1 + p.water_change) * w0 - w_fixed); names.append("water")
    pulse = np.array([c in PULSES for c in var], float)
    if p.pulse_min > 0 and pulse.any():
        A.append(-pulse); b.append(-p.pulse_min * total); names.append("pulses")

    res = linprog(-v, A_ub=np.array(A), b_ub=np.array(b), bounds=list(zip(lo, hi)), method="highs")
    relaxed = []
    if res.status != 0 and "water" in names:                    # drop the water cap if it cannot be met
        k = names.index("water")
        A.pop(k); b.pop(k); names.pop(k); relaxed.append("water")
        res = linprog(-v, A_ub=np.array(A), b_ub=np.array(b), bounds=list(zip(lo, hi)), method="highs")
    if res.status != 0:
        return {"ok": False, "reason": f"Optimiser found no feasible plan ({res.message})."}

    x = res.x
    marg = dict(zip(names, -res.ineqlin.marginals))             # Rs per unit of each constraint
    rows = []
    for i, c in enumerate(var):
        o = opts.loc[c]
        rows.append({"crop": c, "current_ha": round(cur[i]), "optimal_ha": round(x[i]),
                     "change_ha": round(x[i] - cur[i]), "sow": o["sow"], "harvest": o["harvest"],
                     "income_rs_ha": float(o["income_rs_ha"]),
                     "income_p10": None if pd.isna(o.get("income_p10")) else float(o["income_p10"]),
                     "irr_mm": float(o["irr_mm"]), "p_feasible": float(o["p_feasible"]),
                     "at_upper": bool(hi[i] > 0 and x[i] >= hi[i] - 1e-6), "at_lower": bool(cur[i] > 0 and x[i] <= lo[i] + 1e-6)})
    for c, a in fixed.items():
        rows.append({"crop": c, "current_ha": round(a), "optimal_ha": round(a), "change_ha": 0, "fixed": True,
                     "why_fixed": why(c), "irr_mm": fixed_irr[c]})
    rows.sort(key=lambda r: -r["optimal_ha"])
    inc_before, inc_after = float(v @ cur), float(v @ x)
    w_after = float(irr @ x) + w_fixed
    return {
        "ok": True, "params": asdict(p), "relaxed": relaxed, "rows": rows,
        "land": {"total_ha": round(total), "usable_fallow_ha": round(usable), "fixed_ha": round(sum(fixed.values())),
                 "used_ha": round(float(x.sum()) + sum(fixed.values())), "idle_ha": round(free - float(x.sum()))},
        "income": {"before_cr": round(inc_before / 1e7, 2), "after_cr": round(inc_after / 1e7, 2),
                   "change_cr": round((inc_after - inc_before) / 1e7, 2)},
        "water": {"before_mcm": round(w0 * HAMM_TO_MCM, 2), "after_mcm": round(w_after * HAMM_TO_MCM, 2),
                  "change_mcm": round((w_after - w0) * HAMM_TO_MCM, 2)},
        "shadow": {"land_rs_per_ha": round(marg.get("land", 0.0)),
                   "water_rs_per_1000m3": round(marg.get("water", 0.0) * 100) if "water" in marg else None,
                   "pulses_rs_per_ha": round(marg["pulses"]) if "pulses" in marg else None},
        "binding": [k for k, m in marg.items() if abs(m) > 1e-6],
    }
