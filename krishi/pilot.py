"""Satellite pilot districts: plug richer, district-specific data into KrishiSetu.

Currently one pilot: **Mandya, Karnataka**, from the BAH2026 project (CropVision): a
satellite + weather feature cube (Sentinel-1/2, Landsat, MODIS, CHIRPS, ERA5-Land) turned
into a FAO-56 water balance every 8 days for Rabi 2024-25, and a crop-type map.
`tools/import_bah2026.py` copies the parts we use into data/mandya/pilot.json.

What the pilot changes for that district (everything else in KrishiSetu is unchanged):

A. Measured water stress replaces the flat irrigation guess as the water-risk signal.
   For each (crop, sowing month), the satellite months that fall in the crop's window give
   the observed moisture stress (0 = wet, 1 = dry), rain and crop water demand (ETc).
       factor     = 1 - STRESS_WEIGHT x stress x min(1, water_need / THIRST_REF_MM)
       exp_score  = exp_score x factor          (thirsty crops in stressed months lose most)
   The window's observed rain also replaces the modelled rain in the "rain cover" check.
   Months with no satellite data (Jun-Nov) are left unadjusted and flagged.

B. Real land use. The crop map gives each mapped crop's actual area (Paddy, Ragi, Maize;
   plus Sugarcane, Coconut and Fallow, which KrishiSetu does not model). Mapped crops count
   as grown in the district. A land budget caps how much land any recommendation may shift:
       usable land   = FALLOW_USABLE x fallow area
       cap per crop  = min(LAND_CAP_SHARE x cropland, usable land)
   The cap is a PLACEHOLDER for the proposal's price-arrival ceiling, which needs mandi
   arrivals data we do not have yet.

Limits: one season (Rabi 2024-25) of satellite data, used as "what these months look like"
for any year; crop labels come from ESA WorldCereal, not field surveys.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

from .config import ROOT

DATA_DIR = ROOT / "data"
PILOTS = {("karnataka", "mandya"): DATA_DIR / "mandya"}

STRESS_WEIGHT = 0.5      # how hard measured stress can cut a crop's score (max 50%)
THIRST_REF_MM = 800      # water need at which a crop feels the full stress penalty
STRESS_FLAG = 0.6        # window stress at or above this raises a condition
LAND_CAP_SHARE = 0.10    # no single crop may gain more than 10% of cropland
FALLOW_USABLE = 0.5      # share of fallow land assumed usable for a new crop


def _months(sow: str, harvest: str) -> list[int]:
    s, h = pd.Period(sow, "M"), pd.Period(harvest, "M")
    return [p.month for p in pd.period_range(s, h, freq="M")]


class Pilot:
    def __init__(self, folder: Path):
        self.folder = folder
        self.data = json.loads((folder / "pilot.json").read_text())
        self.by_month = {m["month_num"]: m for m in self.data["monthly"]}
        self.land = {c["krishi_crop"]: c for c in self.data["land"]["sourced"] if c["krishi_crop"]}
        self.classes = {c["name"]: c for c in self.data["land"]["sourced"]}

    # ---- A: measured water ---------------------------------------------------
    def window(self, sow: str, harvest: str) -> dict:
        ms = _months(sow, harvest)
        got = [self.by_month[m] for m in ms if m in self.by_month]
        if not got:
            return {"sat_coverage": 0.0}
        return {
            "sat_coverage": round(len(got) / len(ms), 2),
            "sat_stress": round(float(np.mean([g["stress"] for g in got])), 3),
            "sat_rain_mm": round(sum(g["rain_mm"] for g in got), 1),
            "sat_etc_mm": round(sum(g["etc_mm"] for g in got), 1),
            "sat_critical_pct": round(float(np.mean([g["critical_pct"] for g in got])), 1),
        }

    def et0_by_month(self) -> dict:
        """Measured reference ET (mm/day) by calendar month, for the FAO-56 scorer."""
        return {m["month_num"]: m["et0_mm_day"] for m in self.data["monthly"] if m.get("et0_mm_day")}

    def adjust(self, agg: pd.DataFrame, stress_penalty: bool = True) -> pd.DataFrame:
        """Add satellite columns; for scorers without their own water balance (rule_based, ml_yield,
        economic) also re-weight exp_score / score_p10 by measured stress. FAO-56-based scorers
        already use the satellite ET0, so they pass stress_penalty=False (no double counting)."""
        out = agg.copy()
        w = pd.DataFrame([self.window(s, h) for s, h in zip(out["sow"], out["harvest"])], index=out.index)
        out = out.join(w)
        thirst = np.minimum(1.0, out["water_need_mm"] / THIRST_REF_MM)
        stress = out.get("sat_stress", pd.Series(np.nan, index=out.index)).fillna(0)
        factor = (1 - STRESS_WEIGHT * stress * thirst).round(3) if stress_penalty else pd.Series(1.0, index=out.index)
        out["sat_factor"] = factor
        out["exp_score_model"] = out["exp_score"]
        out["exp_score"] = (out["exp_score"] * factor).round(3)
        out["score_p10"] = (out["score_p10"] * factor).round(3)
        # B: satellite-mapped crops are grown in the district
        out["sat_area_ha"] = out["crop"].map(lambda c: self.land[c]["area_ha"] if c in self.land else np.nan)
        mapped = out["sat_area_ha"].fillna(0) > 0
        out.loc[mapped, "grown_in"] = "district"
        return out.sort_values("exp_score", ascending=False).reset_index(drop=True)

    # ---- B: land baseline for the optimiser ----------------------------------
    def land_current(self) -> tuple[dict, float, dict]:
        """(KrishiSetu crop -> ha today, fallow ha, other crops -> ha) from the satellite crop map."""
        cur = {c: v["area_ha"] for c, v in self.land.items() if v["area_ha"] > 0}
        fallow = self.classes.get("Fallow", {}).get("area_ha", 0.0)
        other = {n: c["area_ha"] for n, c in self.classes.items() if not c["krishi_crop"] and n != "Fallow"}
        return cur, fallow, other

    def fixed_crop_water(self) -> list[dict]:
        """Irrigation demand of land held by crops KrishiSetu does not model (sugarcane, coconut),
        over the satellite months: sum of max(0, Kc x ET0 x days - effective rain), FAO-56."""
        from .agronomy import FIXED_CROPS_KC, effective_rain
        _, _, other = self.land_current()
        out = []
        for name, ha in other.items():
            kc = FIXED_CROPS_KC.get(name)
            if not kc:
                continue
            need = sum(max(0.0, kc * m["et0_mm_day"] * 30.4 - float(effective_rain(m["rain_mm"])))
                       for m in self.data["monthly"])
            out.append({"crop": name, "area_ha": ha, "kc": kc, "irr_mm": round(need),
                        "water_mcm": round(need * ha * 10 / 1e6, 1)})
        return out

    # ---- B: land budget -------------------------------------------------------
    def land_budget(self, shortlist: list) -> dict:
        crop_ha = self.data["source"]["cropland_ha"]
        fallow = self.classes.get("Fallow", {}).get("area_ha", 0.0)
        usable = FALLOW_USABLE * fallow
        cap = min(LAND_CAP_SHARE * crop_ha, usable)
        rows = []
        for r in shortlist:
            if r["tier"] == "discouraged":
                continue
            cur = self.land.get(r["crop"])
            rows.append({"crop": r["crop"], "tier": r["tier"],
                         "current_ha": cur["area_ha"] if cur else None,
                         "current_pct": cur["pct"] if cur else None,
                         "max_new_ha": round(cap)})
        return {"cropland_ha": crop_ha, "fallow_ha": fallow, "usable_fallow_ha": round(usable),
                "cap_per_crop_ha": round(cap), "cap_share": LAND_CAP_SHARE, "fallow_usable": FALLOW_USABLE,
                "classes": self.data["land"]["sourced"], "crops": rows,
                "note": "The cap is a placeholder for the proposal's price-arrival ceiling "
                        "(needs mandi arrivals data). Shares from ESA WorldCereal labels."}

    # ---- plain findings for the policy page ------------------------------------
    def findings(self, shortlist: list) -> list[str]:
        src, sea, cls = self.data["source"], self.data["season"], self.classes
        out = []
        f = cls.get("Fallow")
        if f:
            low = [r["crop"] for r in shortlist if r["tier"] != "discouraged" and r["water_need_mm"] <= 400][:4]
            out.append(f"{f['pct']:.0f}% of Mandya's cropland ({f['area_ha']:,.0f} ha) lay fallow in {src['season']}."
                       + (f" Low-water crops that pass KrishiSetu's tests could use it: {', '.join(low)}." if low else ""))
        s = cls.get("Sugarcane")
        if s:
            out.append(f"Sugarcane, the thirstiest crop in the district, holds {s['pct']:.0f}% of cropland "
                       f"({s['area_ha']:,.0f} ha), while most cropland was in critical irrigation urgency in "
                       f"{sea['critical_periods']} of {sea['n_periods']} eight-day periods.")
        r = cls.get("Ragi/Millet")
        if r:
            out.append(f"Ragi is the anchor crop at {r['pct']:.0f}% of cropland ({r['area_ha']:,.0f} ha): "
                       "seed, know-how and markets for it already exist.")
        cane = next((w for w in self.fixed_crop_water() if w["crop"] == "Sugarcane"), None)
        thrifty = [r for r in shortlist if r["tier"] != "discouraged" and r.get("irr_mm") is not None]
        if cane and thrifty:
            best = min(thrifty[:6], key=lambda r: r["irr_mm"] or 1e9)
            freed = cane["water_mcm"] * 0.10
            if best["irr_mm"] and best["irr_mm"] > 0:
                ha = freed * 1e6 / 10 / best["irr_mm"]
                out.append(f"Sugarcane needs about {cane['irr_mm']:,} mm of irrigation per hectare over Dec-May "
                           f"(FAO-56 with satellite ET0), {cane['water_mcm']:,.0f} million m3 in all. Moving 10% of it "
                           f"would free about {freed:,.0f} million m3, enough to irrigate {ha:,.0f} ha of {best['crop']}.")
        dry = max(self.data["monthly"], key=lambda m: m["stress"])
        out.append(f"Driest month: {dry['label']}, moisture stress {dry['stress']:.2f}, {dry['rain_mm']:.0f} mm of rain "
                   f"against {dry['etc_mm']:.0f} mm of crop water demand.")
        return out

    def summary(self) -> dict:
        d = self.data
        return {k: d[k] for k in ("source", "land", "monthly", "periods", "season", "growth", "ml", "layers", "programmes")}


@lru_cache(maxsize=None)
def _load(folder: str) -> Pilot | None:
    p = Path(folder)
    return Pilot(p) if (p / "pilot.json").exists() else None


def get(state: str | None, district: str | None) -> Pilot | None:
    """The pilot for a region, or None if the region has no pilot (or its data isn't imported)."""
    folder = PILOTS.get(((state or "").lower().strip(), (district or "").lower().strip()))
    return _load(str(folder)) if folder else None


def available() -> list[dict]:
    return [{"state": s, "district": d, "imported": (f / "pilot.json").exists()} for (s, d), f in PILOTS.items()]
