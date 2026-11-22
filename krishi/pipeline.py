"""Orchestration: load data -> build contexts -> (weather model x scorer) -> ranked options."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .config import MSP_FILE, SEASON_MONTHS, WEATHER_VARS
from .crops import generate_crop_conditions
from .data import detect_precip_mode, load_dataset, pick_region
from .msp import load_msp, msp_summary
from .scoring import ScoringContext
from .weather import WeatherContext


@dataclass
class Prepared:
    df: pd.DataFrame
    state: str
    district: str
    precip_mode: str
    crops: pd.DataFrame
    wctx: WeatherContext
    sctx: ScoringContext


def prepare(csv=None, state=None, district=None, precip_unit="auto",
            irrigation=350.0, verbose=True, msp_file=None, msp_year=None, df=None) -> Prepared:
    """`df`: an already-loaded, cleaned dataset (skips loading; used by the web server cache)."""
    df = load_dataset(csv) if df is None else df
    wx_vars = [v for v in WEATHER_VARS if v in df]
    if verbose:
        print(f"Rows: {len(df):,} | weather variables: {wx_vars}")
        print(df[wx_vars].describe().loc[["min", "50%", "max"]].round(2).to_string())
        print("Seasons in data:", sorted(df["season"].unique()))
    unknown = sorted(set(df["season"]) - set(SEASON_MONTHS))
    if unknown:
        print(f"WARNING: seasons not in SEASON_MONTHS will be ignored: {unknown}")

    mode = detect_precip_mode(df["precipitation"]) if precip_unit == "auto" else precip_unit
    if verbose:
        print(f"Precipitation unit assumed: {mode}  (override with --precip-unit)")

    state, district = pick_region(df, state, district)
    if verbose:
        print(f"\nRegion: {district.title()}, {state.title()}")

    grp = ["year", "season"]
    wx_d = (df[(df["state"] == state) & (df["district"] == district)]
            .groupby(grp)[wx_vars].mean().reset_index())
    wx_s = df[df["state"] == state].groupby(grp)[wx_vars].mean().reset_index()
    crops = generate_crop_conditions()
    msp = None                       # MSP datasheet: optional, only the economic scorer needs it
    if msp_file or MSP_FILE.exists():
        msp = load_msp(msp_file, msp_year)
        if verbose:
            print(msp_summary(msp, crops["crop"]))
    return Prepared(df, state, district, mode, crops,
                    WeatherContext(state, district, wx_d, wx_s, mode),
                    ScoringContext(crops, df, state, district, mode, irrigation, msp=msp))


def forecast_bands(central: pd.DataFrame, samples: list) -> pd.DataFrame:
    """Central forecast plus 10th/90th percentile columns when there are several samples."""
    out = central.copy()
    if len(samples) > 1:
        for col in ("temp_c", "rain_mm"):
            arr = np.vstack([s[col].to_numpy(float) for s in samples])
            out[f"{col}_p10"] = np.round(np.nanpercentile(arr, 10, axis=0), 2)
            out[f"{col}_p90"] = np.round(np.nanpercentile(arr, 90, axis=0), 2)
    return out
