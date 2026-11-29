"""Sourced crop water parameters (FAO-56 / FAO-33) and reference-ET estimation.

Used by the `fao56` and `income` scorers. The older `rule_based` scorer keeps the synthetic table
in crops.py, so old results stay reproducible.

Sources
  [FAO56]  Allen, Pereira, Raes & Smith (1998). Crop evapotranspiration. FAO Irrigation and
           Drainage Paper 56. Table 11 (stage lengths) and Table 12 (Kc ini / mid / end).
  [FAO33]  Doorenbos & Kassam (1979). Yield response to water. FAO I&D Paper 33. Table 24 (Ky,
           total growing period).
  [FAO24]  Doorenbos & Pruitt (1977). FAO I&D Paper 24: Blaney-Criddle method and the
           daytime-hours table p.
  [SCS]    USDA Soil Conservation Service effective-rainfall formula, as used in FAO CROPWAT.

`flag` marks every value that is NOT taken directly from those tables:
  "fao"      Kc and Ky as tabulated
  "proxy"    FAO has no entry; the nearest listed crop is used (named in `note`)
  "assumed"  no FAO-33 Ky; a value from the same crop group is assumed
Stage lengths are FAO examples or scaled to typical Indian durations; check them for your
region. Temperature ranges are carried over from crops.py and still need sourcing (EcoCrop).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .crops import generate_crop_conditions

# crop: (Kc_ini, Kc_mid, Kc_end, (ini, dev, mid, late) days, Ky, flag, note)
FAO = {
    "Rice":      (1.05, 1.20, 0.75, (30, 30, 60, 30), 1.10, "assumed",
                  "FAO56 rice Kc; Ky not in FAO33, 1.1 commonly used; +3 mm/day percolation added"),
    "Wheat":     (0.30, 1.15, 0.40, (15, 25, 50, 30), 1.15, "fao", "FAO56 spring wheat, Central India Nov"),
    "Maize":     (0.30, 1.20, 0.60, (20, 35, 40, 30), 1.25, "fao", "FAO56 grain maize, India dry season"),
    "Bajra":     (0.30, 1.00, 0.30, (15, 25, 40, 25), 0.90, "proxy",
                  "FAO56 millet; Ky of sorghum assumed (millet not in FAO33)"),
    "Jowar":     (0.30, 1.05, 0.55, (20, 35, 40, 30), 0.90, "fao", "FAO56/FAO33 sorghum"),
    "Ragi":      (0.30, 1.00, 0.30, (20, 30, 40, 25), 0.90, "proxy",
                  "FAO56 millet (finger millet not listed); Ky of sorghum assumed"),
    "Gram":      (0.40, 1.00, 0.35, (20, 30, 40, 20), 1.15, "proxy", "FAO56 chickpea Kc; Ky of beans assumed"),
    "Tur":       (0.40, 1.15, 0.35, (30, 45, 70, 35), 1.15, "proxy",
                  "Pigeon pea not in FAO56; dry-bean Kc and Ky, long-duration stages"),
    "Moong":     (0.40, 1.05, 0.35, (15, 25, 25, 15), 1.15, "proxy", "FAO56 green gram/cowpea Kc; Ky of beans"),
    "Urad":      (0.40, 1.05, 0.35, (15, 25, 30, 15), 1.15, "proxy", "FAO56 green gram/cowpea Kc; Ky of beans"),
    "Groundnut": (0.40, 1.15, 0.60, (25, 35, 45, 25), 0.70, "fao", "FAO56/FAO33 groundnut"),
    "Soyabean":  (0.40, 1.15, 0.50, (20, 25, 45, 20), 0.85, "fao", "FAO56/FAO33 soybean; stages scaled to ~110 days"),
    "Sunflower": (0.35, 1.05, 0.35, (25, 35, 45, 25), 0.95, "fao", "FAO56/FAO33 sunflower"),
    "Cotton":    (0.35, 1.18, 0.60, (30, 50, 60, 55), 0.85, "fao", "FAO56/FAO33 cotton"),
    "Mustard":   (0.35, 1.05, 0.35, (20, 30, 40, 25), 1.00, "assumed",
                  "FAO56 rapeseed Kc, stages scaled to Indian rabi mustard; Ky assumed"),
    "Potato":    (0.50, 1.15, 0.75, (25, 30, 30, 20), 1.10, "fao", "FAO56 potato, semi-arid; FAO33 Ky"),
    "Onion":     (0.70, 1.05, 0.75, (15, 25, 70, 40), 1.10, "fao", "FAO56 dry onion, arid Oct/Jan; FAO33 Ky"),
    "Sesamum":   (0.35, 1.10, 0.25, (20, 30, 40, 20), 1.00, "assumed", "FAO56 sesame; Ky assumed"),
}
RICE_PERCOLATION_MM_DAY = 3.0          # puddled-field percolation + seepage, added to rice demand

# Non-KrishiSetu crops that occupy land in pilot districts (used for water accounting only).
FIXED_CROPS_KC = {"Sugarcane": 1.25, "Coconut": 0.95, "Paddy": 1.20}   # FAO56 mid-season Kc

# Approximate state centroid latitudes (deg N) for the Blaney-Criddle daytime-hours factor.
STATE_LAT = {
    "andhra pradesh": 15.9, "arunachal pradesh": 28.2, "assam": 26.2, "bihar": 25.6,
    "chhattisgarh": 21.3, "goa": 15.3, "gujarat": 22.3, "haryana": 29.1, "himachal pradesh": 31.9,
    "jharkhand": 23.6, "karnataka": 15.3, "kerala": 10.5, "madhya pradesh": 23.5,
    "maharashtra": 19.5, "manipur": 24.7, "meghalaya": 25.5, "mizoram": 23.2, "nagaland": 26.2,
    "odisha": 20.5, "orissa": 20.5, "punjab": 31.1, "rajasthan": 27.0, "sikkim": 27.5,
    "tamil nadu": 11.1, "telangana": 17.9, "tripura": 23.9, "uttar pradesh": 26.8,
    "uttarakhand": 30.1, "west bengal": 22.9, "jammu and kashmir": 33.8, "delhi": 28.6,
    "puducherry": 11.9, "chandigarh": 30.7, "dadra and nagar haveli": 20.2,
}
DISTRICT_LAT = {("karnataka", "mandya"): 12.5}

# [FAO24] mean daily share of annual daytime hours p, by latitude (N), Jan..Dec.
_P_TABLE = {
    0: [.27] * 12,
    10: [.26, .27, .27, .28, .28, .29, .29, .28, .28, .27, .26, .26],
    20: [.25, .26, .27, .28, .29, .30, .30, .29, .28, .26, .25, .25],
    30: [.24, .25, .27, .29, .31, .32, .31, .30, .28, .26, .24, .23],
    40: [.22, .24, .27, .30, .32, .34, .33, .31, .28, .25, .22, .21],
}


def latitude(state: str, district: str) -> float:
    return DISTRICT_LAT.get((state, district), STATE_LAT.get(state, 22.0))


def daytime_p(lat: float, month: int) -> float:
    lat = float(np.clip(abs(lat), 0, 40))
    lo = int(lat // 10 * 10)
    hi = min(lo + 10, 40)
    a, b = _P_TABLE[lo][month - 1], _P_TABLE[hi][month - 1]
    return a + (b - a) * (lat - lo) / 10 if hi != lo else a


def et0_blaney_criddle(temp_c, month: int, lat: float):
    """[FAO24] ET0 = p (0.46 T + 8), mm/day. Needs only mean temperature; rough (+/- 20-25%)."""
    return np.maximum(0.0, daytime_p(lat, month) * (0.46 * np.asarray(temp_c, float) + 8))


def effective_rain(p_month):
    """[SCS] monthly effective rainfall (mm) from monthly rainfall (mm)."""
    p = np.maximum(0.0, np.asarray(p_month, float))
    return np.where(p <= 250, p * (125 - 0.2 * p) / 125, 125 + 0.1 * p)


def kc_curve(kc_ini, kc_mid, kc_end, stages, n_points: int):
    """FAO-56 piecewise-linear Kc over the season, sampled at n_points evenly spaced days."""
    ini, dev, mid, late = stages
    total = ini + dev + mid + late
    t = (np.arange(n_points) + 0.5) / n_points * total
    return np.interp(t, [0, ini, ini + dev, ini + dev + mid, total],
                     [kc_ini, kc_ini, kc_mid, kc_mid, kc_end])


def monthly_kc(crop: str, n_months: int) -> np.ndarray:
    """Average Kc in each of the n_months the season is spread over."""
    k = FAO[crop]
    curve = kc_curve(k[0], k[1], k[2], k[3], n_months * 30)
    return curve.reshape(n_months, 30).mean(axis=1)


def season_months(crop: str) -> int:
    return max(3, int(round(sum(FAO[crop][3]) / 30.4)))


def crop_table() -> pd.DataFrame:
    """Synthetic temperature/humidity/wind table (crops.py) + sourced FAO water parameters.
    season_months follows the FAO stage lengths."""
    base = generate_crop_conditions().set_index("crop")
    rows = []
    for crop, (ki, km, ke, st, ky, flag, note) in FAO.items():
        r = base.loc[crop].to_dict()
        r.update(crop=crop, season_months=season_months(crop), season_days=sum(st),
                 kc_ini=ki, kc_mid=km, kc_end=ke, stage_days="/".join(map(str, st)), ky=ky,
                 water_source=flag, water_note=note)
        rows.append(r)
    return pd.DataFrame(rows)
