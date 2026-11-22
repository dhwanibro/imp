"""Loading and cleaning the Kaggle district-level dataset."""
from __future__ import annotations

import glob
import os

import pandas as pd


def _find_col(df: pd.DataFrame, *keys: str, exclude: tuple = ()) -> str | None:
    for c in df.columns:
        lc = c.lower()
        if any(k in lc for k in keys) and not any(e in lc for e in exclude):
            return c
    return None


def standardise(df: pd.DataFrame) -> pd.DataFrame:
    """Rename the CSV's columns to: state, district, year, season, crop, area, production,
    temperature, precipitation, humidity, wind_speed, soil_type, N, P, K (whatever exists)."""
    df = df.copy()
    df.columns = [c.strip() for c in df.columns]
    lower = {c.lower(): c for c in df.columns}
    cols = {
        "state": _find_col(df, "state"),
        "district": _find_col(df, "district"),
        "year": _find_col(df, "year", exclude=("code",)),
        "season": _find_col(df, "season"),
        "crop": _find_col(df, "crop_name") or _find_col(df, "crop", exclude=("year",)),
        "area": _find_col(df, "area"),
        "production": _find_col(df, "production"),
        "temperature": _find_col(df, "temp"),
        "precipitation": _find_col(df, "precip", "rain"),
        "humidity": _find_col(df, "humid"),
        "wind_speed": _find_col(df, "wind"),
        "soil_type": _find_col(df, "soil"),
        "N": lower.get("n"), "P": lower.get("p"), "K": lower.get("k"),
    }
    missing = [k for k in ("year", "temperature", "precipitation") if cols[k] is None]
    if missing:
        raise ValueError(f"Could not find columns for {missing}. CSV columns: {list(df.columns)}")

    out = pd.DataFrame({k: df[v] for k, v in cols.items() if v is not None})
    for k in ("year", "area", "production", "temperature", "precipitation",
              "humidity", "wind_speed", "N", "P", "K"):
        if k in out:
            out[k] = pd.to_numeric(out[k], errors="coerce")
    for k in ("state", "district", "season", "crop", "soil_type"):
        if k in out:
            out[k] = out[k].astype(str).str.strip().str.lower().str.replace("_", " ")
    for k, default in (("state", "all"), ("district", "all"), ("season", "whole year")):
        if k not in out:
            out[k] = default
    if out["temperature"].median() > 100:          # Kelvin -> Celsius
        out["temperature"] = out["temperature"] - 273.15
    out = out.dropna(subset=["year", "temperature", "precipitation"])
    out["year"] = out["year"].astype(int)
    return out


def load_dataset(csv: str | None = None) -> pd.DataFrame:
    if csv:
        return standardise(pd.read_csv(csv))

    import kagglehub  # imported here so --csv works without it

    path = kagglehub.dataset_download("vihith12/crop-yield-prediction-dataset")
    print("Dataset path:", path)
    files = sorted(f for f in glob.glob(os.path.join(path, "**", "*"), recursive=True)
                   if os.path.isfile(f))
    report = []
    for f in files:
        if not f.lower().endswith((".csv", ".xlsx", ".xls")):
            continue
        raw = None
        try:
            raw = pd.read_csv(f) if f.lower().endswith(".csv") else pd.read_excel(f)
            return standardise(raw)
        except Exception as e:
            cols = list(raw.columns) if raw is not None else "?"
            report.append(f"  {os.path.relpath(f, path)}  columns={cols}\n    -> {e}")
    raise FileNotFoundError("No usable table found:\n" + "\n".join(report))


def detect_precip_mode(series: pd.Series) -> str:
    """Unit is undocumented: median of positive values < 25 -> mm/day, else mm per season."""
    pos = series[series > 0]
    return "mm_day" if len(pos) and pos.median() < 25 else "mm_season"


def pick_region(df: pd.DataFrame, state: str | None, district: str | None) -> tuple[str, str]:
    if district:
        m = df[df["district"] == district.lower().strip()]
        if state:
            m = m[m["state"] == state.lower().strip()]
        if len(m):
            return m.groupby(["state", "district"]).size().idxmax()
        print(f"District '{district}' not found. Some options: "
              f"{sorted(df['district'].unique())[:15]} ...")
    return df.groupby(["state", "district"]).size().idxmax()
