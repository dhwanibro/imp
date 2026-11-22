"""
KrishiSetu (IMP) - baseline crop recommender
============================================

Dataset : kaggle vihith12/crop-yield-prediction-dataset (district level, India)
          columns: state_names, district_names, crop_year, season_names, crop_names,
                   area, temperature, wind_speed, precipitation, humidity,
                   soil_type, N, P, K, production

Pipeline
  1. WeatherModel : for one district (state fallback), fits a linear trend per
                    season on ALL weather variables (temperature, precipitation,
                    humidity, wind_speed), then turns the seasonal forecasts into a
                    MONTHLY forecast for the next N months (default 8).
  2. Ideal crop-growth conditions : FAKE (synthetic, seeded) table for ~18 Indian
                    crops, saved to output/crop_conditions.csv. Replace with real
                    agronomy data (ICAR / TNAU / FAO EcoCrop) later.
  3. CropMapper   : for every crop x sowing month that fits in the horizon:
                      - RULE-BASED WATER CHECK: 0.8*rain + irrigation >= 85% of need
                      - temperature suitability (must be >= 0.4 to be feasible)
                      - humidity + wind: soft penalties
                      - "seen in data": was this crop grown in this district/state
                        in the matching season?
                      - historical yield of the crop in the district vs national
                    and returns the best crop + sowing month.

Run
  pip install kagglehub pandas numpy scikit-learn
  python crop_reco.py                                   # busiest district in the data
  python crop_reco.py --state maharashtra --district pune --start 2026-10 --irrigation 350
  python crop_reco.py --csv path/to/file.csv

Assumptions you should check (printed on every run)
  * The data has no months, only seasons. Kharif/Rabi/... are mapped to months in
    SEASON_MONTHS, and each month gets the average of the seasons that cover it.
  * Precipitation unit is unknown: guessed as mm/day if the median is < 25, else mm per
    season. Override with --precip-unit mm_day | mm_month | mm_season.
"""
from __future__ import annotations

import argparse
import glob
import os

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
WEATHER_VARS = ["temperature", "precipitation", "humidity", "wind_speed"]

# Months each season covers (used to turn seasonal values into monthly weather).
SEASON_MONTHS = {
    "kharif": [6, 7, 8, 9, 10],
    "rabi": [11, 12, 1, 2, 3],
    "summer": [3, 4, 5, 6],
    "autumn": [9, 10, 11],
    "winter": [12, 1, 2],
    "whole year": list(range(1, 13)),
}
# Months in which a crop of that season is normally SOWN.
SEASON_SOW = {
    "kharif": [6, 7, 8],
    "rabi": [10, 11, 12],
    "summer": [2, 3, 4],
    "autumn": [8, 9, 10],
    "winter": [11, 12, 1],
    "whole year": list(range(1, 13)),
}

OUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


# --------------------------------------------------------------------------- #
# 1. Data
# --------------------------------------------------------------------------- #
def _find_col(df: pd.DataFrame, *keys: str, exclude: tuple = ()) -> str | None:
    for c in df.columns:
        lc = c.lower()
        if any(k in lc for k in keys) and not any(e in lc for e in exclude):
            return c
    return None


def standardise(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [c.strip() for c in df.columns]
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
    }
    missing = [k for k in ("year", "temperature", "precipitation") if cols[k] is None]
    if missing:
        raise ValueError(f"Could not find columns for {missing}. CSV columns: {list(df.columns)}")

    out = pd.DataFrame({k: df[v] for k, v in cols.items() if v is not None})
    for k in ("year", "area", "production", "temperature", "precipitation", "humidity", "wind_speed"):
        if k in out:
            out[k] = pd.to_numeric(out[k], errors="coerce")
    for k in ("state", "district", "season", "crop"):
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
    pos = series[series > 0]
    return "mm_day" if len(pos) and pos.median() < 25 else "mm_season"


def pick_region(df: pd.DataFrame, state: str | None, district: str | None) -> tuple[str, str]:
    if district:
        m = df[df["district"] == district.lower().strip()]
        if state:
            m = m[m["state"] == state.lower().strip()]
        if len(m):
            g = m.groupby(["state", "district"]).size()
            return g.idxmax()
        print(f"District '{district}' not found. Some options: "
              f"{sorted(df['district'].unique())[:15]} ...")
    return df.groupby(["state", "district"]).size().idxmax()


# --------------------------------------------------------------------------- #
# 2. Weather model (deliberately basic)
# --------------------------------------------------------------------------- #
class WeatherModel:
    """Per-season linear trend on each weather variable -> monthly forecast."""

    def __init__(self, precip_mode: str = "mm_day", history_years: int = 15):
        self.precip_mode = precip_mode
        self.history_years = history_years

    def fit(self, primary: pd.DataFrame, fallback: pd.DataFrame | None = None) -> "WeatherModel":
        """primary/fallback: columns year, season, <weather vars> (district / state level)."""
        self.models: dict = {}
        self.vars = [v for v in WEATHER_VARS if v in primary]
        seasons = set(primary["season"]) | (set(fallback["season"]) if fallback is not None else set())
        for s in seasons:
            if s not in SEASON_MONTHS:
                continue
            d = None
            for src in (primary, fallback):
                if src is None:
                    continue
                cand = src[src["season"] == s].sort_values("year").tail(self.history_years)
                if cand["year"].nunique() >= 4:
                    d = cand
                    break
            if d is None:
                continue
            X = d[["year"]].values
            self.models[s] = {}
            for v in self.vars:
                y = d[v].values.astype(float)
                ok = ~np.isnan(y)
                if ok.sum() < 4:
                    continue
                lr = LinearRegression().fit(X[ok], y[ok])
                # clip to what was observed so a linear trend can't run away
                self.models[s][v] = (lr, float(np.nanmin(y)), float(np.nanmax(y)))
        if not self.models:
            raise ValueError("Not enough yearly history per season to fit the weather model.")
        return self

    def _predict(self, season: str, var: str, year: int) -> float:
        if var not in self.models[season]:
            return np.nan
        lr, lo, hi = self.models[season][var]
        return float(np.clip(lr.predict(np.array([[year]]))[0], lo, hi))

    def _monthly(self, season: str, var: str, year: int) -> float:
        val = self._predict(season, var, year)
        if var == "precipitation" and not np.isnan(val):
            if self.precip_mode == "mm_day":
                val *= 30.4
            elif self.precip_mode == "mm_season":
                val /= len(SEASON_MONTHS[season])
        return val

    def backtest(self, wx: pd.DataFrame, holdout: int = 3) -> dict:
        """Fit without the last `holdout` years, report MAE on them (raw dataset units)."""
        years = sorted(wx["year"].unique())
        if len(years) < holdout + 6:
            return {}
        cut = years[-holdout]
        m = WeatherModel(self.precip_mode, self.history_years).fit(wx[wx["year"] < cut])
        errs: dict = {"temperature": [], "precipitation": []}
        for _, r in wx[wx["year"] >= cut].iterrows():
            if r["season"] not in m.models:
                continue
            for v in errs:
                p = m._predict(r["season"], v, int(r["year"]))
                if not np.isnan(p):
                    errs[v].append(abs(p - r[v]))
        return {f"{v}_MAE": float(np.mean(e)) for v, e in errs.items() if e}

    def forecast(self, start: pd.Timestamp, horizon: int = 8) -> pd.DataFrame:
        names = {"temperature": "temp_c", "precipitation": "rain_mm",
                 "humidity": "humidity_pct", "wind_speed": "wind_speed"}
        rows = []
        for k in range(horizon):
            d = start + pd.DateOffset(months=k)
            row = {"date": d.strftime("%Y-%m"), "month": MONTHS[d.month - 1], "month_num": d.month}
            covering = [s for s in self.models if d.month in SEASON_MONTHS[s]] or list(self.models)
            for v in self.vars:
                vals = [self._monthly(s, v, d.year) for s in covering]
                vals = [x for x in vals if not np.isnan(x)]
                row[names[v]] = round(float(np.mean(vals)), 2) if vals else np.nan
            rows.append(row)
        return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# 3. FAKE ideal growth conditions
# --------------------------------------------------------------------------- #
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
    for _, c in crops.iterrows():
        for a in c["aliases"].split("|"):
            if (a.startswith("=") and name == a[1:]) or (not a.startswith("=") and a in name):
                return c["crop"]
    return None


def crop_stats(df: pd.DataFrame, crops: pd.DataFrame, state: str, district: str):
    """Yield prior (0-1, 0.5 = national average) and where each crop was seen."""
    if "crop" not in df:
        return {}, {}, {}
    key_map = {n: match_crop(n, crops) for n in df["crop"].unique()}
    d = df.assign(crop_key=df["crop"].map(key_map)).dropna(subset=["crop_key"])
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


# --------------------------------------------------------------------------- #
# 4. Mapper: forecast -> water validation -> best crop
# --------------------------------------------------------------------------- #
def _trapezoid(x, a, b, c, d):
    """1 inside [b, c], ramps to 0 at a and d, 0 outside [a, d]."""
    x = np.asarray(x, dtype=float)
    up = np.clip((x - a) / max(b - a, 1e-9), 0, 1)
    down = np.clip((d - x) / max(d - c, 1e-9), 0, 1)
    return np.minimum(up, down)


class CropMapper:
    EFFECTIVE_RAIN = 0.8      # share of rainfall that actually reaches the crop
    WATER_OK_RATIO = 0.85     # supply/need needed to pass the water rule
    TEMP_OK = 0.4             # min temperature suitability to be feasible
    YIELD_WEIGHT = 0.3        # how much historical yield nudges the ranking

    def __init__(self, crops, prior=None, seen_district=None, seen_state=None, irrigation_mm=0.0):
        self.crops = crops
        self.prior = prior or {}
        self.seen_d = seen_district or {}
        self.seen_s = seen_state or {}
        self.irrigation_mm = irrigation_mm

    def water_check(self, need_mm, rain_mm):
        supply = self.EFFECTIVE_RAIN * rain_mm + self.irrigation_mm
        ratio = supply / need_mm
        score = min(ratio, 1.0) if ratio <= 1.5 else 1.5 / ratio   # mild waterlogging penalty
        return ratio >= self.WATER_OK_RATIO, ratio, score

    def seen_factor(self, crop, sow_month):
        seasons = [s for s, ms in SEASON_SOW.items() if sow_month in ms]
        if any(s in self.seen_d.get(crop, ()) for s in seasons):
            return 1.0, "district"
        if any(s in self.seen_s.get(crop, ()) for s in seasons):
            return 0.85, "state"
        return (0.5, "none") if (self.seen_d or self.seen_s) else (1.0, "n/a")

    def evaluate(self, forecast: pd.DataFrame) -> pd.DataFrame:
        n = len(forecast)
        has_h = "humidity_pct" in forecast and forecast["humidity_pct"].notna().any()
        has_w = "wind_speed" in forecast and forecast["wind_speed"].notna().any()
        rows = []
        for _, c in self.crops.iterrows():
            L = int(c["season_months"])
            for i in range(n - L + 1):
                w = forecast.iloc[i:i + L]
                t_score = float(_trapezoid(w["temp_c"], c["temp_abs_min"], c["temp_opt_min"],
                                           c["temp_opt_max"], c["temp_abs_max"]).mean())
                rain = float(w["rain_mm"].sum())
                water_ok, ratio, w_score = self.water_check(c["water_need_mm"], rain)
                h_factor = 1.0
                if has_h:
                    h = float(_trapezoid(w["humidity_pct"], c["hum_opt_min"] - 25, c["hum_opt_min"],
                                         c["hum_opt_max"], c["hum_opt_max"] + 25).mean())
                    h_factor = 0.5 + 0.5 * h
                wind_factor = 1.0
                if has_w:
                    wind = float(w["wind_speed"].mean())
                    wind_factor = 1.0 if wind <= c["wind_max"] else max(0.5, c["wind_max"] / wind)
                seen_f, seen_in = self.seen_factor(c["crop"], int(w["month_num"].iloc[0]))
                prior = self.prior.get(c["crop"], 0.5)
                score = (t_score * w_score * h_factor * wind_factor * seen_f
                         * ((1 - self.YIELD_WEIGHT) + self.YIELD_WEIGHT * prior))
                rows.append({
                    "crop": c["crop"],
                    "sow": w["date"].iloc[0],
                    "harvest": w["date"].iloc[-1],
                    "season_rain_mm": round(rain),
                    "water_need_mm": c["water_need_mm"],
                    "water_ratio": round(ratio, 2),
                    "water_ok": water_ok,
                    "temp_score": round(t_score, 2),
                    "humid_factor": round(h_factor, 2),
                    "grown_in": seen_in,
                    "yield_prior": round(prior, 2),
                    "score": round(score, 3),
                    "feasible": bool(water_ok and t_score >= self.TEMP_OK),
                })
        cols = ["crop", "sow", "harvest", "season_rain_mm", "water_need_mm", "water_ratio", "water_ok",
                "temp_score", "humid_factor", "grown_in", "yield_prior", "score", "feasible"]
        return pd.DataFrame(rows, columns=cols).sort_values("score", ascending=False).reset_index(drop=True)

    def best(self, table: pd.DataFrame) -> pd.Series:
        feasible = table[table["feasible"]]
        return (feasible if len(feasible) else table).iloc[0]


# --------------------------------------------------------------------------- #
# CLI
# --------------------------------------------------------------------------- #
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", help="use a local CSV instead of downloading from Kaggle")
    ap.add_argument("--state")
    ap.add_argument("--district")
    ap.add_argument("--start", default=(pd.Timestamp.today() + pd.DateOffset(months=1)).strftime("%Y-%m"),
                    help="first forecast month, YYYY-MM (default: next month)")
    ap.add_argument("--horizon", type=int, default=8, help="months to forecast")
    ap.add_argument("--irrigation", type=float, default=350.0,
                    help="irrigation water available per crop season, mm")
    ap.add_argument("--precip-unit", default="auto", choices=["auto", "mm_day", "mm_month", "mm_season"])
    args = ap.parse_args()

    os.makedirs(OUT_DIR, exist_ok=True)
    df = load_dataset(args.csv)

    wx_vars = [v for v in WEATHER_VARS if v in df]
    print(f"Rows: {len(df):,} | weather variables: {wx_vars}")
    print(df[wx_vars].describe().loc[["min", "50%", "max"]].round(2).to_string())
    print("Seasons in data:", sorted(df["season"].unique()))
    unknown = sorted(set(df["season"]) - set(SEASON_MONTHS))
    if unknown:
        print(f"WARNING: seasons not in SEASON_MONTHS will be ignored: {unknown}")

    mode = detect_precip_mode(df["precipitation"]) if args.precip_unit == "auto" else args.precip_unit
    print(f"Precipitation unit assumed: {mode}  (override with --precip-unit)")

    state, district = pick_region(df, args.state, args.district)
    print(f"\nRegion: {district.title()}, {state.title()}")

    grp = ["year", "season"]
    wx_d = (df[(df["state"] == state) & (df["district"] == district)]
            .groupby(grp)[wx_vars].mean().reset_index())
    wx_s = df[df["state"] == state].groupby(grp)[wx_vars].mean().reset_index()

    model = WeatherModel(mode).fit(wx_d, wx_s)
    print(f"Seasons modelled: {sorted(model.models)} | history {int(wx_d['year'].min())}-{int(wx_d['year'].max())}")
    bt = model.backtest(wx_d)
    if bt:
        print("Backtest, last 3 years (dataset units):", {k: round(v, 2) for k, v in bt.items()})

    forecast = model.forecast(pd.Timestamp(args.start + "-01"), args.horizon)
    print("\n=== Monthly weather forecast ===")
    print(forecast.drop(columns="month_num").to_string(index=False))

    crops = generate_crop_conditions()
    crops.to_csv(os.path.join(OUT_DIR, "crop_conditions.csv"), index=False)

    prior, seen_d, seen_s = crop_stats(df, crops, state, district)
    mapper = CropMapper(crops, prior, seen_d, seen_s, irrigation_mm=args.irrigation)
    table = mapper.evaluate(forecast)
    best = mapper.best(table)

    forecast.to_csv(os.path.join(OUT_DIR, "weather_forecast.csv"), index=False)
    table.to_csv(os.path.join(OUT_DIR, "crop_recommendations.csv"), index=False)

    print("\n=== Top 10 crop x sowing-month options ===")
    print(table.head(10).to_string(index=False))

    print("\n=== Best feasible crop per sowing month ===")
    per_month = (table[table["feasible"]].sort_values("score", ascending=False)
                 .drop_duplicates("sow").sort_values("sow"))
    print(per_month[["sow", "crop", "harvest", "score", "grown_in"]].to_string(index=False)
          if len(per_month) else "No feasible crop for any sowing month - more irrigation or a longer horizon needed.")

    tag = "" if best["feasible"] else "  (NOT feasible - best of a bad lot)"
    print(f"\nRECOMMENDATION: {best['crop']}, sow {best['sow']}, harvest {best['harvest']}, "
          f"score {best['score']}{tag}")
    print(f"Outputs written to {OUT_DIR}")


if __name__ == "__main__":
    main()
