"""KrishiSetu web dashboard: a thin FastAPI layer over the `krishi` package.

The model code is untouched; this file only
  1. loads the dataset once and caches per-region contexts and fitted scorers,
  2. runs  weather model x scorer -> aggregate  exactly like krishi/cli.py does,
  3. adds the proposal's three-tier labels ("recommended", "recommended with conditions",
     "discouraged") and the policy levers each condition points to (Deliverable 2).

Endpoints
  GET  /api/meta      regions, model names, defaults, tier thresholds, data source
  POST /api/run       one weather model + one scorer -> forecast, ranked options, tiers
  POST /api/compare   every weather model x every scorer (like --compare)
  GET  /              the dashboard (server/static/index.html)
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from krishi import pilot as PILOT
from krishi import agronomy as AGRO
from krishi.allocate import AllocParams, allocate, current_land_from_data
from krishi.config import MSP_FILE
from krishi.msp import MissingMSPError, msp_summary
from krishi.pipeline import forecast_bands, prepare
from krishi.registry import SCORERS, WEATHER_MODELS
from krishi.scoring import aggregate, best_option, best_per_month
from krishi.weather import backtest

STATIC = Path(__file__).resolve().parent / "static"

# --------------------------------------------------------------------------- #
# Tier rules. Thresholds are deliberately simple and shown in the UI so the team
# can argue about them. p_feasible must also clear the request's min_prob.
# --------------------------------------------------------------------------- #
TIER_RULES = {
    "recommend_p_feasible": 0.80,   # "recommended" needs this weather confidence...
    "recommend_score": 0.50,        # ...and at least this expected score, and no conditions
    "discourage_score": 0.20,       # below this expected score -> discouraged
    "rain_cover_ok": 0.85,          # effective rain / water need below this = irrigation-dependent
    "temp_marginal": 0.70,          # temperature suitability below this = marginal
    "thin_margin_pct": 10.0,        # MSP over C2 cost below this % = thin margin (economic scorer)
    "yield_loss": 0.85,             # FAO-56 scorers: relative yield below this = water stress cuts yield
}

# condition code -> (label shown on the crop, policy lever it points to)
LEVERS = {
    "weather_risk": "Crop insurance (PMFBY) and a contingency seed plan",
    "irrigation": "Assured irrigation / micro-irrigation support; check block groundwater stress",
    "not_local": "Extension support: demo plots, training, certified seed supply",
    "temp": "Heat/cold-tolerant varieties or shifted sowing date",
    "no_msp": "Procurement centre or price support / market linkage",
    "thin_margin": "Input-cost support or credit at sowing",
    "low_score": "Agronomic review before promoting",
    "measured_stress": "PMKSY micro-irrigation (Per Drop More Crop), prioritised in high-urgency command areas",
    "yield_loss": "Protective irrigation at critical stages, or a shorter-duration variety",
    "loss_making": "Price support / procurement, or input-cost support, before promoting",
}


class State:
    df: pd.DataFrame | None = None
    source: str = "not loaded"
    demo: bool = False
    msp_file: str | None = None
    lock = threading.Lock()
    prep_cache: dict = {}
    scorer_cache: dict = {}


S = State()


def load_data(csv: str | None = None, demo: bool = False, msp_file: str | None = None) -> None:
    """Load the dataset once. Falls back to synthetic demo data if Kaggle is unreachable."""
    from krishi.data import load_dataset, standardise
    S.msp_file = msp_file
    if not demo:
        try:
            S.df = load_dataset(csv)
            S.source = csv or "Kaggle: vihith12/crop-yield-prediction-dataset"
            return
        except Exception as e:  # noqa: BLE001
            print(f"\n!! Could not load real data ({e}).\n!! Falling back to SYNTHETIC demo data.\n")
    import sys
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tests"))
    from mock_data import make_mock
    regions = [("Maharashtra", ["Pune", "Nashik"]), ("Punjab", ["Ludhiana"]), ("Karnataka", ["Mandya"])]
    from mock_data import CROPS
    crops = {**CROPS, "Ragi": 1.5, "Moong(Green Gram)": 0.5, "Urad": 0.5}     # demo: include Mandya's ragi
    S.df = standardise(pd.read_csv(make_mock(Path(tempfile.mkdtemp()) / "mock.csv", regions=regions, crops=crops)))
    S.source, S.demo = "Synthetic demo data (tests/mock_data.py) - NOT real", True


def _records(df: pd.DataFrame) -> list:
    """DataFrame -> JSON-safe list of dicts (numpy types and NaN handled by pandas)."""
    return json.loads(df.to_json(orient="records"))


def _prepared(state, district, precip_unit, irrigation, msp_year):
    key = (state, district, precip_unit, float(irrigation), msp_year)
    if key not in S.prep_cache:
        has_msp = bool(S.msp_file) or MSP_FILE.exists()
        S.prep_cache[key] = prepare(state=state, district=district, precip_unit=precip_unit,
                                    irrigation=irrigation, verbose=False, df=S.df,
                                    msp_file=S.msp_file if has_msp else None, msp_year=msp_year)
    return key, S.prep_cache[key]


def _scorer(pkey, prep, name):
    key = (pkey, name)
    if key not in S.scorer_cache:
        try:
            S.scorer_cache[key] = SCORERS.create(name).fit(prep.sctx)
        except MissingMSPError as e:
            raise HTTPException(400, f"The '{name}' scorer needs the MSP datasheet: {e}") from e
    return S.scorer_cache[key]


# --------------------------------------------------------------------------- #
# Tiers
# --------------------------------------------------------------------------- #
def classify(r: dict, min_prob: float) -> dict:
    T = TIER_RULES
    need = r.get("water_need_mm") or np.nan
    fao = r.get("peff_mm") is not None and r.get("etc_mm")
    sat = not fao and (r.get("sat_coverage") or 0) >= 1   # legacy scorers in a pilot district: observed rain
    if fao:
        rain_cover = r["peff_mm"] / r["etc_mm"]           # FAO-56: effective rain / crop water demand
    else:
        rain = r.get("sat_rain_mm") if sat else r.get("season_rain_mm")
        rain_cover = 0.8 * (rain or 0) / need if need else np.nan
    conds = []

    if r["p_feasible"] < min_prob or r["exp_score"] < T["discourage_score"]:
        why = []
        if r.get("p_water_ok", 1) < min_prob:
            why.append(f"water rule fails in {1 - r['p_water_ok']:.0%} of weather futures")
        elif r["p_feasible"] < min_prob:
            why.append(f"temperature rule fails in {1 - r['p_feasible']:.0%} of weather futures")
        if r["exp_score"] < T["discourage_score"]:
            why.append(f"low expected score ({r['exp_score']:.2f})")
        return {"tier": "discouraged", "conditions": [{"code": "fail", "text": "; ".join(why).capitalize()}],
                "rain_cover": rain_cover, "rain_cover_source": "fao56" if fao else "satellite" if sat else "model"}

    if r["p_feasible"] < T["recommend_p_feasible"]:
        conds.append(("weather_risk", f"Feasible in only {r['p_feasible']:.0%} of weather futures"))
    if rain_cover == rain_cover and rain_cover < T["rain_cover_ok"]:
        src = "observed rain (satellite) covers" if sat else "rain covers"
        conds.append(("irrigation", f"{src[0].upper() + src[1:]} ~{rain_cover:.0%} of water need; relies on irrigation"))
    if fao and r.get("rel_yield") is not None and r["rel_yield"] < T["yield_loss"]:
        conds.append(("yield_loss", f"Water stress cuts yield by ~{1 - r['rel_yield']:.0%} (FAO-33, Ky {r.get('ky', 1):.2f})"))
    if r.get("income_rs_ha") is not None and r["income_rs_ha"] < 0:
        conds.append(("loss_making", f"Loses ~Rs {abs(r['income_rs_ha']):,.0f}/ha at MSP after full cost (C2)"))
    if r.get("sat_stress") is not None and r["sat_stress"] >= PILOT.STRESS_FLAG:
        conds.append(("measured_stress", f"Satellite: moisture stress {r['sat_stress']:.2f} in these months (2024-25); "
                                         f"{r['sat_rain_mm']:.0f} mm rain vs {r['sat_etc_mm']:.0f} mm crop demand"))
    if r.get("grown_in") != "district":
        where = "only elsewhere in the state" if r.get("grown_in") == "state" else "not in this state"
        conds.append(("not_local", f"Not historically grown in this district ({where})"))
    if r.get("temp_score", 1) < T["temp_marginal"]:
        conds.append(("temp", f"Temperature only marginally suitable ({r['temp_score']:.2f})"))
    if "msp_known" in r:
        if not r["msp_known"]:
            conds.append(("no_msp", "No MSP in the datasheet for this crop"))
        elif r.get("margin_pct") is not None and r["margin_pct"] < T["thin_margin_pct"]:
            conds.append(("thin_margin", f"Thin MSP margin over C2 cost ({r['margin_pct']:.0f}%)"))
    if not conds and r["exp_score"] < T["recommend_score"]:
        conds.append(("low_score", f"Moderate expected score ({r['exp_score']:.2f})"))

    tier = "recommended" if not conds else "conditional"
    return {"tier": tier, "rain_cover": rain_cover, "rain_cover_source": "fao56" if fao else "satellite" if sat else "model",
            "conditions": [{"code": c, "text": t, "lever": LEVERS[c]} for c, t in conds]}


def _with_tiers(agg: pd.DataFrame, min_prob: float) -> list:
    rows = _records(agg)
    for r in rows:
        r.update(classify(r, min_prob))
        if r["rain_cover"] != r["rain_cover"]:
            r["rain_cover"] = None
    return rows


def _shortlist(rows: list, min_prob: float) -> list:
    """Best sowing month per crop: prefer options that clear min_prob, then by expected score."""
    best = {}
    for r in sorted(rows, key=lambda r: (r["p_feasible"] >= min_prob, r["exp_score"]), reverse=True):
        best.setdefault(r["crop"], r)
    order = {"recommended": 0, "conditional": 1, "discouraged": 2}
    return sorted(best.values(), key=lambda r: (order[r["tier"]], -r["exp_score"]))


# --------------------------------------------------------------------------- #
# API
# --------------------------------------------------------------------------- #
app = FastAPI(title="KrishiSetu")


class RunReq(BaseModel):
    state: str | None = None
    district: str | None = None
    start: str = Field(default_factory=lambda: (pd.Timestamp.today() + pd.DateOffset(months=1)).strftime("%Y-%m"))
    horizon: int = Field(8, ge=3, le=12)
    irrigation: float = Field(350.0, ge=0, le=3000)
    precip_unit: str = "auto"
    msp_year: str | None = None
    weather_model: str = "bootstrap"
    scorer: str = Field(default_factory=lambda: "income" if MSP_FILE.exists() else "fao56")
    samples: int = Field(100, ge=10, le=500)
    min_prob: float = Field(0.5, ge=0, le=1)
    seed: int = 0
    # land allocation optimiser (income scorer only)
    max_gain: float = Field(0.10, ge=0, le=1)
    max_drop: float = Field(0.50, ge=0, le=1)
    water_change: float = Field(0.0, ge=-0.5, le=2)
    pulse_min: float = Field(0.0, ge=0, le=0.6)
    risk: float = Field(0.3, ge=0, le=1)
    fallow_usable: float = Field(0.5, ge=0, le=1)


@app.get("/api/meta")
def meta():
    if S.df is None:
        raise HTTPException(503, "Data not loaded")
    regions = (S.df.groupby("state")["district"].apply(lambda s: sorted(s.unique())).to_dict())
    default_state, default_district = S.df.groupby(["state", "district"]).size().idxmax()
    years = S.df["year"]
    return {
        "source": S.source, "demo": S.demo,
        "rows": int(len(S.df)), "years": [int(years.min()), int(years.max())],
        "regions": {k: list(v) for k, v in sorted(regions.items())},
        "default_region": [default_state, default_district],
        "weather_models": WEATHER_MODELS.names(), "scorers": SCORERS.names(),
        "msp_available": bool(S.msp_file) or MSP_FILE.exists(),
        "defaults": RunReq().model_dump(),
        "tier_rules": TIER_RULES, "levers": LEVERS,
        "pilots": [{**p, "in_dataset": bool(((S.df["state"] == p["state"]) & (S.df["district"] == p["district"])).any())}
                   for p in PILOT.available()],
    }


def _check(req: RunReq):
    if req.weather_model not in WEATHER_MODELS.names():
        raise HTTPException(400, f"Unknown weather model {req.weather_model}")
    if req.scorer not in SCORERS.names():
        raise HTTPException(400, f"Unknown scorer {req.scorer}")
    try:
        return pd.Timestamp(req.start + "-01")
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, "start must be YYYY-MM") from e


@app.post("/api/run")
def run(req: RunReq):
    start = _check(req)
    with S.lock:
        pkey, prep = _prepared(req.state, req.district, req.precip_unit, req.irrigation, req.msp_year)
        make = lambda: WEATHER_MODELS.create(req.weather_model, precip_mode=prep.precip_mode)  # noqa: E731
        model = make().fit(prep.wctx)
        bt = backtest(make, prep.wctx)
        central = model.predict(start, req.horizon)
        samples = model.sample(start, req.horizon, req.samples, req.seed)
        fc = forecast_bands(central, samples)
        scorer = _scorer(pkey, prep, req.scorer)
        agg = aggregate([scorer.evaluate(s) for s in samples])

    pilot = PILOT.get(prep.state, prep.district)
    fao = getattr(scorer, "water_model", None) == "fao56"
    if pilot:
        agg = pilot.adjust(agg, stress_penalty=not fao)
    best, ok = best_option(agg, req.min_prob)
    options = _with_tiers(agg, req.min_prob)
    shortlist = _shortlist(options, req.min_prob)
    msp = prep.sctx.msp
    allocation = _allocation(agg, prep, pilot, start, req)
    return {
        "region": {"state": prep.state, "district": prep.district,
                   "matched_request": (req.district or "").lower().strip() in ("", prep.district)},
        "precip_mode": prep.precip_mode,
        "model": {"weather": req.weather_model, "scorer": req.scorer,
                  "probabilistic": bool(model.probabilistic), "samples": len(samples),
                  "seasons": model.seasons},
        "backtest": {k: (None if v != v else round(float(v), 3)) for k, v in bt.items()},
        "ml_metrics": {k: round(float(v), 3) for k, v in (getattr(scorer, "metrics", None) or {}).items()},
        "msp": msp_summary(msp, prep.crops["crop"]) if msp is not None else None,
        "forecast": _records(fc.drop(columns="month_num")),
        "best": {**_records(pd.DataFrame([best]))[0], "meets_threshold": ok},
        "best_per_month": _records(best_per_month(agg, req.min_prob)[["sow", "crop", "harvest", "exp_score",
                                                                        "p_feasible", "grown_in"]]),
        "options": options,
        "shortlist": shortlist,
        "pilot": ({"name": pilot.data["source"]["project"], "season": pilot.data["source"]["season"],
                   "findings": pilot.findings(shortlist), "land": pilot.land_budget(shortlist),
                   "rules": {"stress_weight": PILOT.STRESS_WEIGHT, "thirst_ref_mm": PILOT.THIRST_REF_MM,
                             "stress_flag": PILOT.STRESS_FLAG}} if pilot else None),
        "allocation": allocation,
        "water_model": "fao56" if fao else "rule",
        "crop_conditions": _records((AGRO.crop_table() if fao else prep.crops).drop(columns=["aliases"], errors="ignore")),
    }


def _allocation(agg, prep, pilot, start, req):
    if "income_rs_ha" not in agg:
        return {"ok": False, "reason": "Choose the 'income' scorer to run the land allocation optimiser."}
    params = AllocParams(max_gain=req.max_gain, max_drop=req.max_drop, water_change=req.water_change,
                         pulse_min=req.pulse_min, risk=req.risk, fallow_usable=req.fallow_usable)
    if pilot:
        cur, fallow, other = pilot.land_current()
        src = f"satellite crop map, {pilot.data['source']['season']}"
    else:
        cur, year = current_land_from_data(prep.df, prep.crops, prep.state, prep.district, start.month)
        fallow, other, src = 0.0, {}, f"district dataset, {year}" if year else "none"
    out = allocate(agg, cur, fallow, params, req.min_prob)
    out["baseline_source"] = src
    out["other_land"] = [{"crop": k, "area_ha": round(v)} for k, v in other.items()]
    if pilot:
        out["fixed_crop_water"] = pilot.fixed_crop_water()
    return out


@app.post("/api/compare")
def compare(req: RunReq):
    start = _check(req)
    rows = []
    with S.lock:
        pkey, prep = _prepared(req.state, req.district, req.precip_unit, req.irrigation, req.msp_year)
        scorers = {}
        for n in SCORERS.names():
            try:
                scorers[n] = _scorer(pkey, prep, n)
            except HTTPException:
                pass
        for wname in WEATHER_MODELS.names():
            make = lambda w=wname: WEATHER_MODELS.create(w, precip_mode=prep.precip_mode)  # noqa: E731
            model = make().fit(prep.wctx)
            bt = backtest(make, prep.wctx)
            samples = model.sample(start, req.horizon, req.samples, req.seed)
            for sname, sc in scorers.items():
                agg = aggregate([sc.evaluate(s) for s in samples])
                best, ok = best_option(agg, req.min_prob)
                rows.append({"weather_model": wname, "scorer": sname, "crop": best["crop"], "sow": best["sow"],
                             "p_feasible": float(best["p_feasible"]), "exp_score": float(best["exp_score"]),
                             "meets_threshold": ok,
                             **{k: (None if bt.get(k) is None or bt[k] != bt[k] else round(float(bt[k]), 2))
                                for k in ("temp_MAE", "precip_MAE", "temp_cov80", "precip_cov80")}})
    return {"region": {"state": prep.state, "district": prep.district}, "rows": rows}


# --------------------------------------------------------------------------- #
# Grower (hobby / individual) view: plain-language advice re-ranked by a goal.
# The proposal's "context-specific recommendations based on selected objectives".
# --------------------------------------------------------------------------- #
# crop -> (common name, group, nutrition 0-1, nutrition note).
# Nutrition scores are INDICATIVE placeholders (team to source from NIN's IFCT 2017).
CROP_PROFILE = {
    "Rice": ("Paddy", "cereal", 0.35, "Staple energy food"),
    "Wheat": ("Wheat", "cereal", 0.45, "Staple grain with some protein"),
    "Maize": ("Corn", "cereal", 0.40, "Energy-rich grain"),
    "Bajra": ("Pearl millet", "millet", 0.80, "Millet rich in iron and zinc"),
    "Jowar": ("Sorghum", "millet", 0.75, "Fibre-rich millet"),
    "Ragi": ("Finger millet", "millet", 0.90, "Very high in calcium"),
    "Gram": ("Chickpea", "pulse", 0.90, "High-protein pulse"),
    "Tur": ("Pigeon pea", "pulse", 0.85, "High-protein pulse"),
    "Moong": ("Green gram", "pulse", 0.90, "High-protein, easy to digest"),
    "Urad": ("Black gram", "pulse", 0.85, "High-protein pulse"),
    "Groundnut": ("Peanut", "oilseed", 0.70, "Protein and healthy fats"),
    "Soyabean": ("Soybean", "oilseed", 0.85, "Highest protein of any crop here"),
    "Sunflower": ("Sunflower", "oilseed", 0.50, "Oilseed"),
    "Mustard": ("Mustard", "oilseed", 0.45, "Oilseed"),
    "Sesamum": ("Sesame", "oilseed", 0.60, "Seeds rich in calcium"),
    "Cotton": ("Cotton", "fibre", 0.00, "Not a food crop"),
    "Potato": ("Potato", "vegetable", 0.50, "Vegetable staple"),
    "Onion": ("Onion", "vegetable", 0.45, "Kitchen essential"),
}

WATER_LEVELS = {"rain": 0, "some": 150, "regular": 350, "plenty": 700}   # irrigation mm/season
GOALS = {
    "harvest": "Best harvest",
    "water": "Save water",
    "nutrition": "Most nutritious",
    "easy": "Easiest to grow",
    "earn": "Earn more (MSP)",
}


class GrowReq(BaseModel):
    state: str | None = None
    district: str | None = None
    start: str = Field(default_factory=lambda: (pd.Timestamp.today() + pd.DateOffset(months=1)).strftime("%Y-%m"))
    water: str = "regular"
    goal: str = "harvest"


def _confidence(p):
    if p >= 0.9:
        return "Works in almost every year"
    if p >= 0.7:
        return "Works in most years"
    return "Works in about half of years: a gamble"


def _thirst(need):
    return "Light drinker" if need < 400 else "Moderate water" if need < 700 else "Thirsty crop"


@app.get("/api/grow/meta")
def grow_meta():
    return {"goals": GOALS, "water_levels": list(WATER_LEVELS), "profiles": CROP_PROFILE}


@app.post("/api/grow")
def grow(req: GrowReq):
    if req.goal not in GOALS or req.water not in WATER_LEVELS:
        raise HTTPException(400, "Unknown goal or water level")
    start = pd.Timestamp(req.start + "-01")
    irrigation = WATER_LEVELS[req.water]
    econ = "economic" in SCORERS.names() and (bool(S.msp_file) or MSP_FILE.exists())
    with S.lock:
        pkey, prep = _prepared(req.state, req.district, "auto", irrigation, None)
        make = lambda: WEATHER_MODELS.create("bootstrap", precip_mode=prep.precip_mode)  # noqa: E731
        model = make().fit(prep.wctx)
        samples = model.sample(start, 8, 100, 0)
        fc = forecast_bands(model.predict(start, 8), samples)
        scorer = _scorer(pkey, prep, "income" if econ else "fao56")
        agg = aggregate([scorer.evaluate(s) for s in samples])

    pilot = PILOT.get(prep.state, prep.district)
    if pilot:
        agg = pilot.adjust(agg, stress_penalty=False)
    rows = _with_tiers(agg, 0.5)
    ok = [r for r in rows if r["p_feasible"] >= 0.5 and r["exp_score"] > 0]
    if not ok:
        return {"region": {"state": prep.state, "district": prep.district}, "picks": [], "forecast": _records(fc),
                "goal": GOALS[req.goal], "message": "nothing"}

    # best sowing month per crop (by expected score), then re-rank by goal
    best = {}
    for r in sorted(ok, key=lambda r: r["exp_score"], reverse=True):
        best.setdefault(r["crop"], r)
    cands = list(best.values())
    smax = max(r["exp_score"] for r in cands) or 1
    needs = [r["water_need_mm"] for r in cands]
    incomes = [r["income_rs_ha"] for r in cands if r.get("income_rs_ha") is not None]
    inc_hi = max(incomes) if incomes else 0
    nlo, nhi = min(needs), max(needs)
    cond = {c["crop"]: c for c in _records(prep.crops)}

    def goal_factor(r):
        if req.goal == "water":
            return 1 - (r["water_need_mm"] - nlo) / ((nhi - nlo) or 1)
        if req.goal == "nutrition":
            return CROP_PROFILE.get(r["crop"], ("", "", 0.5))[2]
        if req.goal == "easy":
            local = {"district": 1.0, "state": 0.6}.get(r.get("grown_in"), 0.2)
            short = 1 - (cond[r["crop"]]["season_months"] - 3) / 3 * 0.6
            return (local + short + r["p_feasible"]) / 3
        if req.goal == "earn":
            if r.get("income_rs_ha") is None or inc_hi <= 0:
                return 0.3
            return float(np.clip(r["income_rs_ha"] / inc_hi, 0, 1))
        return 1.0

    for r in cands:
        fit = r["exp_score"] / smax
        r["goal_fit"] = round(goal_factor(r), 3)
        r["rank_score"] = round(fit if req.goal == "harvest" else 0.5 * fit + 0.5 * r["goal_fit"], 3)
    cands.sort(key=lambda r: r["rank_score"], reverse=True)

    picks = []
    for r in cands:
        name, group, nut, note = CROP_PROFILE.get(r["crop"], (r["crop"], "other", 0.5, ""))
        why, watch = [], []
        if r.get("sat_area_ha") and r["sat_area_ha"] == r["sat_area_ha"]:
            why.append(f"Satellites show about {r['sat_area_ha']:,.0f} ha of it already growing in your district")
        elif r.get("grown_in") == "district":
            why.append("Farmers in your district already grow it")
        if r.get("temp_score", 0) >= 0.9:
            why.append("The temperatures suit it well")
        if r["p_feasible"] >= 0.9:
            why.append("It holds up even in dry or hot years")
        if req.goal == "water" or r["water_need_mm"] < 450:
            line = f"Needs only about {int(r['water_need_mm'])} mm of water over the season"
            why.insert(0, line) if req.goal == "water" else why.append(line)
        if req.goal == "nutrition" or nut >= 0.8:
            why.insert(0, note) if req.goal == "nutrition" else why.append(note)
        if r.get("income_rs_ha") is not None and r["income_rs_ha"] > 0 and (req.goal == "earn" or r["income_rs_ha"] >= 0.6 * inc_hi):
            line = f"Earns about Rs {r['income_rs_ha']:,.0f} per hectare over full costs if sold at MSP"
            why.insert(0, line) if req.goal == "earn" else why.append(line)
        for c in r["conditions"]:
            if c["code"] == "irrigation":
                extra = f" (about {r['irr_mm']:,.0f} mm over the season)" if r.get("irr_mm") else ""
                watch.append(f"Rain covers only about {int(round((r['rain_cover'] or 0) * 100))}% of its water, so plan to water it{extra}")
            elif c["code"] == "not_local":
                watch.append("Not common in your district, so seeds and advice may be harder to find")
            elif c["code"] == "temp":
                watch.append("Temperatures are on the edge of what it likes")
            elif c["code"] == "measured_stress":
                watch.append(f"Satellites showed fields here running dry in these months last season "
                             f"({r['sat_rain_mm']:.0f} mm rain vs {r['sat_etc_mm']:.0f} mm needed)")
            elif c["code"] == "yield_loss":
                watch.append(f"Even with your watering, dry spells could cut the harvest by about {1 - r['rel_yield']:.0%}")
            elif c["code"] == "loss_making":
                watch.append("At the government support price it doesn't cover its full costs")
            elif c["code"] == "weather_risk":
                watch.append("A bad-weather year could ruin it")
            elif c["code"] == "no_msp" and req.goal == "earn":
                watch.append("No government support price for this crop yet")
        if group == "fibre" and req.goal == "nutrition":
            continue
        picks.append({
            "crop": r["crop"], "common": name, "group": group, "sow": r["sow"], "harvest": r["harvest"],
            "months": int(cond[r["crop"]]["season_months"]), "confidence": _confidence(r["p_feasible"]),
            "p_feasible": r["p_feasible"], "thirst": _thirst(r["water_need_mm"]),
            "water_need_mm": r["water_need_mm"], "rain_cover": r["rain_cover"],
            "match": r["rank_score"], "why": why[:3], "watch": watch[:2], "tier": r["tier"],
            "nutrition": nut, "msp": r.get("msp_rs_q") if r.get("msp_known") else None,
            "income_rs_ha": r.get("income_rs_ha"), "irr_mm": r.get("irr_mm"), "rel_yield": r.get("rel_yield"),
        })
    return {"region": {"state": prep.state, "district": prep.district}, "goal": GOALS[req.goal],
            "pilot": bool(pilot), "picks": picks, "forecast": _records(fc.drop(columns="month_num")), "demo": S.demo}


@app.get("/api/pilot")
def pilot_summary(state: str = "karnataka", district: str = "mandya"):
    p = PILOT.get(state, district)
    if not p:
        raise HTTPException(404, f"No satellite pilot imported for {district}, {state}. "
                                 "Run: python tools/import_bah2026.py ../BAH2026/crop_advisory_ai")
    in_data = bool(S.df is not None and ((S.df["state"] == state) & (S.df["district"] == district)).any())
    return {**p.summary(), "state": state, "district": district, "in_dataset": in_data,
            "assets": f"/pilot-data/{district}", "fixed_crop_water": p.fixed_crop_water(),
            "validation": _validate(p, state, district) if in_data else None}


def _validate(p, state, district):
    """Sanity check: KrishiSetu's climatology for the satellite months vs what the satellite measured
    in one season. Rain: weather model vs CHIRPS; ET0: Blaney-Criddle on modelled temperature vs ERA5
    FAO-56 ET0. One season, so differences mix model error with that year's weather."""
    months = [m["month_num"] for m in p.data["monthly"]]
    first = p.data["monthly"][0]
    with S.lock:
        _, prep = _prepared(state, district, "auto", 350.0, None)
        model = WEATHER_MODELS.create("bootstrap", precip_mode=prep.precip_mode).fit(prep.wctx)
        start = pd.Timestamp(year=pd.Timestamp.today().year, month=first["month_num"], day=1)
        samples = model.sample(start, len(months), 100, 0)
    lat = AGRO.latitude(state, district)
    rows = []
    for i, m in enumerate(p.data["monthly"]):
        rain = np.array([s["rain_mm"].iloc[i] for s in samples], float)
        temp = np.array([s["temp_c"].iloc[i] for s in samples], float)
        et0 = AGRO.et0_blaney_criddle(temp, m["month_num"], lat)
        rows.append({"month": m["label"][:3], "sat_rain_mm": m["rain_mm"],
                     "model_rain_mm": round(float(np.mean(rain)), 1),
                     "model_rain_p10": round(float(np.percentile(rain, 10)), 1),
                     "model_rain_p90": round(float(np.percentile(rain, 90)), 1),
                     "sat_et0": m["et0_mm_day"], "model_et0": round(float(np.mean(et0)), 2)})
    inside = sum(r["model_rain_p10"] <= r["sat_rain_mm"] <= r["model_rain_p90"] for r in rows)
    et0_bias = np.mean([(r["model_et0"] - r["sat_et0"]) / r["sat_et0"] for r in rows])
    return {"rows": rows, "rain_inside_band": inside, "n": len(rows), "et0_bias_pct": round(100 * float(et0_bias), 1),
            "note": "One season of satellite data; a sanity check, not a validation."}


@app.get("/mandya")
def mandya_page():
    return FileResponse(STATIC / "mandya.html")


@app.get("/")
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/grow")
def grow_page():
    return FileResponse(STATIC / "grow.html")


@app.get("/policy")
def policy_page():
    return FileResponse(STATIC / "policy.html")


app.mount("/static", StaticFiles(directory=STATIC), name="static")
if PILOT.DATA_DIR.exists():
    app.mount("/pilot-data", StaticFiles(directory=PILOT.DATA_DIR), name="pilot-data")
