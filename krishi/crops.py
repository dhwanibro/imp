"""Crop knowledge: FAKE ideal growth conditions, crop-name matching, and what the dataset
says about each crop (yield prior, where/when it is grown)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import SEASON_SOW

# key: (aliases, season_months, water_mm, t_opt_lo, t_opt_hi, t_abs_min, t_abs_max,
#       hum_opt_lo, hum_opt_hi, wind_max)
# Alias starting with "=" must match the dataset crop name exactly, else substring match.
_BASE_CROPS = {
    "Rice":       (["rice"],                 4, 1200, 24, 30, 16, 38, 60, 85, 6),
    "Wheat":      (["wheat"],                5,  450, 14, 22,  5, 32, 40, 65, 7),
    "Maize":      (["maize"],                4,  550, 21, 27, 10, 35, 45, 75, 6),
    "Bajra":      (["bajra"],                3,  350, 25, 32, 15, 40, 30, 65, 8),
    "Jowar":      (["jowar", "sorghum"],     4,  450, 26, 30, 15, 40, 35, 70, 7),
    "Ragi":       (["ragi"],                 4,  400, 22, 28, 12, 35, 45, 75, 7),
    "Gram":       (["=gram"],                4,  350, 18, 26,  8, 35, 30, 60, 7),
    "Tur":        (["arhar", "=tur"],        6,  650, 20, 28, 10, 36, 45, 75, 6),
    "Moong":      (["moong"],                3,  300, 25, 32, 15, 38, 45, 75, 6),
    "Urad":       (["urad"],                 3,  350, 25, 32, 15, 38, 50, 80, 6),
    "Groundnut":  (["groundnut"],            4,  500, 22, 28, 14, 36, 45, 75, 6),
    "Soyabean":   (["soya"],                 4,  500, 20, 28, 10, 36, 55, 80, 6),
    "Sunflower":  (["sunflower"],            4,  500, 20, 26, 10, 35, 40, 70, 7),
    "Cotton":     (["cotton"],               6,  750, 22, 30, 15, 38, 45, 75, 6),
    "Mustard":    (["mustard", "rapeseed"],  4,  350, 15, 22,  5, 30, 40, 65, 6),
    "Potato":     (["=potato"],              3,  500, 15, 20,  7, 28, 55, 80, 6),
    "Onion":      (["onion"],                4,  450, 15, 25,  8, 32, 50, 75, 6),
    "Sesamum":    (["sesamum", "sesame"],    3,  350, 25, 32, 15, 38, 40, 70, 6),
}


def generate_crop_conditions(seed: int = 42) -> pd.DataFrame:
    """Synthetic ideal-condition table: base values with small seeded jitter."""
    rng = np.random.default_rng(seed)
    rows = []
    for crop, (aliases, L, water, olo, ohi, amin, amax, hlo, hhi, wmax) in _BASE_CROPS.items():
        rows.append({
            "crop": crop,
            "aliases": "|".join(aliases),
            "season_months": L,
            "water_need_mm": round(water * rng.uniform(0.92, 1.08)),
            "temp_abs_min": round(amin + rng.uniform(-1, 1), 1),
            "temp_opt_min": round(olo + rng.uniform(-1, 1), 1),
            "temp_opt_max": round(ohi + rng.uniform(-1, 1), 1),
            "temp_abs_max": round(amax + rng.uniform(-1, 1), 1),
            "hum_opt_min": round(hlo + rng.uniform(-3, 3), 1),
            "hum_opt_max": round(hhi + rng.uniform(-3, 3), 1),
            "wind_max": round(wmax * rng.uniform(0.9, 1.1), 1),
        })
    return pd.DataFrame(rows)


def match_crop(name: str, crops: pd.DataFrame) -> str | None:
    """Map a dataset crop name (e.g. 'moong(green gram)') to one of our crop keys."""
    for _, c in crops.iterrows():
        for a in c["aliases"].split("|"):
            if (a.startswith("=") and name == a[1:]) or (not a.startswith("=") and a in name):
                return c["crop"]
    return None


def crop_key_map(df: pd.DataFrame, crops: pd.DataFrame) -> dict:
    return {n: match_crop(n, crops) for n in df["crop"].unique()}


def crop_stats(df: pd.DataFrame, crops: pd.DataFrame, state: str, district: str):
    """Returns (prior, seen_district, seen_state).
    prior: crop -> 0..1 (0.5 = district yield equals national yield for that crop)
    seen_*: crop -> set of seasons in which the crop was recorded."""
    if "crop" not in df:
        return {}, {}, {}
    d = df.assign(crop_key=df["crop"].map(crop_key_map(df, crops))).dropna(subset=["crop_key"])
    dist = d[(d["state"] == state) & (d["district"] == district)]
    st = d[d["state"] == state]

    prior = {}
    if {"area", "production"} <= set(d.columns):
        def yld(sub):
            g = sub[sub["area"] > 0].groupby("crop_key")[["production", "area"]].sum()
            return g["production"] / g["area"]
        nat, dy, sy = yld(d), yld(dist), yld(st)
        for k in crops["crop"]:
            base, y = nat.get(k), dy.get(k, sy.get(k))
            if base and y and base > 0:
                prior[k] = float(np.clip(y / base / 2, 0, 1))
    seen_d = dist.groupby("crop_key")["season"].agg(set).to_dict()
    seen_s = st.groupby("crop_key")["season"].agg(set).to_dict()
    return prior, seen_d, seen_s


def pick_season(sow_month: int, seen=()) -> str:
    """Which dataset season does a crop sown in `sow_month` belong to?
    Prefers seasons in which the crop was actually seen, and avoids 'whole year'."""
    cands = [s for s, ms in SEASON_SOW.items() if sow_month in ms]
    ordered = ([s for s in cands if s in seen and s != "whole year"]
               or [s for s in cands if s in seen]
               or [s for s in cands if s != "whole year"]
               or cands)
    return ordered[0] if ordered else "whole year"
