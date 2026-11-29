"""Synthetic dataset with the same columns as the Kaggle one, for tests and offline demos."""
import numpy as np
import pandas as pd

CROPS = {"Rice": 2.5, "Wheat": 2.8, "Maize": 2.5, "Arhar/Tur": 0.8, "Gram": 1.0,
         "Moong(Green Gram)": 0.5, "Cotton(lint)": 0.4, "Soyabean": 1.0, "Potato": 20.0,
         "Sweet potato": 9.0, "Groundnut": 1.2, "Bajra": 1.1, "Sugarcane": 70.0}
SEASONS = {"Kharif     ": (27, 6.0), "Rabi       ": (21, 1.0),
           "Whole Year ": (25, 3.0), "Summer     ": (31, 0.8)}


def make_mock(path, seed=0, years=range(2000, 2016), regions=None, crops=None):
    rng = np.random.default_rng(seed)
    rows = []
    regions = regions or [("Maharashtra", ["Pune", "Nashik"]), ("Punjab", ["Ludhiana"])]
    crop_yields = crops or CROPS
    for st, districts in regions:
        for d in districts:
            soil = rng.choice(["Black", "Red", "Alluvial"])
            for y in years:
                for season, (t0, p0) in SEASONS.items():
                    t = t0 + 0.05 * (y - years[0]) + rng.normal(0, 0.4)
                    p = abs(p0 + rng.normal(0, 0.3 * p0))
                    h = 65 + rng.normal(0, 5)
                    w = abs(2 + rng.normal(0, 0.3))
                    for c in rng.choice(list(crop_yields), 6, replace=False):
                        area = int(rng.integers(50, 2000))
                        eff = 1 + 0.05 * (p - p0) - 0.02 * abs(t - t0) + rng.normal(0, 0.15)
                        rows.append(dict(state_names=st, district_names=d, crop_year=y,
                                         season_names=season, crop_names=c, area=area,
                                         temperature=t, wind_speed=w, precipitation=p, humidity=h,
                                         soil_type=soil, N=80 + rng.normal(0, 5), P=40, K=40,
                                         production=area * crop_yields[c] * max(eff, 0.05)))
    pd.DataFrame(rows).to_csv(path, index=False)
    return path
