"""Smoke tests. Run with:  python tests/test_smoke.py   (or: python -m pytest tests)"""
import importlib.util
import os
import sys
import tempfile

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path[:0] = [ROOT, HERE]

from mock_data import make_mock  # noqa: E402
from krishi.pipeline import prepare  # noqa: E402
from krishi.registry import SCORERS, WEATHER_MODELS  # noqa: E402
from krishi.scoring import aggregate, best_option  # noqa: E402
from krishi.weather import SeasonalForecaster, backtest, fit_trends  # noqa: E402

def make_mock_msp(path):
    """Small MSP table in the same layout as 'IMP MSP Datasheet.xlsx' (values from its 2026-27 rows)."""
    cols = ["Year", "Crop ", "Crop category", "Projected A2+FL cost (₹/q)", "Recommended MSP (₹/q)",
            "Announced MSP (₹/q)", "MSP increase (%)", "MSP as % of A2+FL", "Projected C₂ cost (₹/q)"]
    data = [  # year, crop, A2+FL, MSP, C2   (None -> the sheet's dash placeholder)
        ("2026–27", "Paddy – Common", 1627, 2441, 2162), ("2026–27", "Paddy – Grade A", None, 2461, None),
        ("2026–27", "Jowar – Hybrid", 2682, 4023, 3464), ("2026–27", "Moong", 5438, 8780, 7091),
        ("2026–27", "Groundnut", 5011, 7517, 6225), ("2026–27", "Soybean (Yellow)", 3805, 5708, 4879),
        ("2026–27", "Tur/Arhar", 5496, 8450, 7330), ("2026–27", "Nigerseed", 6701, 10052, 8274),
        ("2025–26", "Paddy – Common", 1579, 2369, 2090), ("2025–26", "Moong", 5845, 8768, 7476),
    ]
    dash = "—"
    rows = [[y, c, "x", a if a else dash, m, m, 0, dash, c2 if c2 else dash] for y, c, a, m, c2 in data]
    pd.DataFrame(rows, columns=cols).to_csv(path, index=False, encoding="utf-8")
    return path


START = pd.Timestamp("2026-10-01")
_PREP = {}


def prep():
    if "p" not in _PREP:
        tmp = tempfile.mkdtemp()
        csv = make_mock(os.path.join(tmp, "mock.csv"))
        msp = make_mock_msp(os.path.join(tmp, "msp.csv"))
        _PREP["p"] = prepare(csv, "maharashtra", "pune", verbose=False, msp_file=msp)
    return _PREP["p"]


def test_all_combinations_run():
    p = prep()
    for sname in SCORERS.names():
        scorer = SCORERS.create(sname).fit(p.sctx)
        for wname in WEATHER_MODELS.names():
            model = WEATHER_MODELS.create(wname, precip_mode=p.precip_mode).fit(p.wctx)
            samples = model.sample(START, 8, 20, 0)
            assert len(samples) == (20 if model.probabilistic else 1)
            agg = aggregate([scorer.evaluate(s) for s in samples])
            assert len(agg) > 0 and agg["p_feasible"].between(0, 1).all()
            row, _ = best_option(agg)
            assert row["crop"]


def test_forecast_shape_and_ranges():
    p = prep()
    for wname in WEATHER_MODELS.names():
        fc = WEATHER_MODELS.create(wname, precip_mode=p.precip_mode).fit(p.wctx).predict(START, 8)
        assert len(fc) == 8 and not fc[["temp_c", "rain_mm"]].isna().any().any()
        assert (fc["rain_mm"] >= 0).all() and fc["humidity_pct"].between(0, 100).all()


def test_baseline_matches_legacy_script():
    p = prep()
    spec = importlib.util.spec_from_file_location("legacy_v1", os.path.join(ROOT, "legacy", "crop_reco_v1.py"))
    legacy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(legacy)
    old = legacy.WeatherModel(p.precip_mode).fit(p.wctx.district_wx, p.wctx.state_wx).forecast(START, 8)
    new = WEATHER_MODELS.create("linear_trend", precip_mode=p.precip_mode).fit(p.wctx).predict(START, 8)
    for col in ("temp_c", "rain_mm", "humidity_pct", "wind_speed"):
        assert np.allclose(old[col], new[col], atol=0.011), col


def test_backtest_runs():
    p = prep()
    for wname in WEATHER_MODELS.names():
        bt = backtest(lambda: WEATHER_MODELS.create(wname, precip_mode=p.precip_mode), p.wctx)
        assert "temp_MAE" in bt and "precip_MAE" in bt


def test_msp_loader_maps_crops_and_picks_base_variety():
    from krishi.msp import load_msp
    path = make_mock_msp(os.path.join(tempfile.mkdtemp(), "msp.csv"))
    m = load_msp(path)                                    # latest year = 2026-27
    assert m.loc["Rice", "msp_rs_q"] == 2441              # Paddy - Common, not Grade A
    assert m.loc["Soyabean", "msp_rs_q"] == 5708          # 'Soybean (Yellow)' -> our 'Soyabean'
    assert m.loc["Tur", "msp_rs_q"] == 8450               # 'Tur/Arhar'
    assert "Wheat" not in m.index and "Nigerseed" not in m.index
    assert abs(m.loc["Rice", "margin_c2"] - (2441 / 2162 - 1)) < 1e-9
    assert load_msp(path, "2025-26").loc["Rice", "msp_rs_q"] == 2369


def test_economic_scorer_only_reranks():
    p = prep()
    base = SCORERS.create("rule_based").fit(p.sctx)
    econ = SCORERS.create("economic").fit(p.sctx)
    fc = WEATHER_MODELS.create("linear_trend", precip_mode=p.precip_mode).fit(p.wctx).predict(START, 8)
    a, b = base.evaluate(fc), econ.evaluate(fc)
    m = a.merge(b, on=["crop", "sow"], suffixes=("_a", "_b"))
    assert len(m) == len(a) == len(b)
    assert (m["feasible_a"] == m["feasible_b"]).all()     # the MSP stage never changes feasibility
    assert b["econ_score"].between(0, 1).all()
    assert b["msp_known"].any() and (~b["msp_known"]).any()
    assert b.loc[~b["msp_known"], "msp_rs_q"].isna().all()   # unpriced crops are flagged, not invented
    assert b.loc[~b["msp_known"], "econ_score"].nunique() == 1   # ...and all get the same neutral value


def test_economic_scorer_needs_msp():
    from krishi.msp import MissingMSPError
    import dataclasses
    p = prep()
    try:
        SCORERS.create("economic").fit(dataclasses.replace(p.sctx, msp=None))
    except MissingMSPError:
        return
    raise AssertionError("expected MissingMSPError")


def test_plugging_in_a_new_model():
    """The whole point of the architecture: a new model is one small class."""
    @WEATHER_MODELS.register("test_mean")
    class HistoricalMean(SeasonalForecaster):
        def fit(self, ctx):
            self.trends = fit_trends(ctx)
            self.keys = list(self.trends)
            return self

        def predict_season(self, season, var, year):
            t = self.trends.get((season, var))
            return float(t.values.mean()) if t is not None else np.nan

    p = prep()
    fc = WEATHER_MODELS.create("test_mean", precip_mode=p.precip_mode).fit(p.wctx).predict(START, 8)
    assert len(fc) == 8


def test_fao56_physics():
    """Kc curve follows FAO-56 stages; ET0 is plausible; more irrigation never lowers yield."""
    from krishi import agronomy as A
    from krishi.scoring.fao56 import FAO56Scorer
    kc = A.monthly_kc("Maize", 4)
    assert kc[0] < kc[2] and abs(kc.max() - 1.20) < 0.05
    et0 = float(A.et0_blaney_criddle(25.0, 4, 20.0))
    assert 3 < et0 < 8
    assert abs(float(A.effective_rain(100)) - 84.0) < 1e-6        # SCS: 100 x (125 - 20) / 125
    p = prep()
    fc = WEATHER_MODELS.create("linear_trend", precip_mode=p.precip_mode).fit(p.wctx).predict(START, 8)
    rel = []
    for irr in (0.0, 300.0):
        p.sctx.irrigation_mm = irr
        t = FAO56Scorer().fit(p.sctx).evaluate(fc)
        rel.append(t.set_index(["crop", "sow"])["rel_yield"])
    p.sctx.irrigation_mm = 350.0
    a, b = rel[0].sort_index(), rel[1].reindex(rel[0].sort_index().index)
    assert (b >= a - 1e-9).all()
    assert {"etc_mm", "peff_mm", "irr_mm", "rel_yield"} <= set(t.columns)


def test_income_scorer_and_allocator():
    from krishi.allocate import AllocParams, allocate
    p = prep()
    samples = WEATHER_MODELS.create("bootstrap", precip_mode=p.precip_mode).fit(p.wctx).sample(START, 8, 20, 0)
    agg = aggregate([SCORERS.create("income").fit(p.sctx).evaluate(s) for s in samples])
    assert "income_rs_ha" in agg and "income_p10" in agg
    priced = agg.dropna(subset=["income_rs_ha"])
    cur = {c: 1000.0 for c in priced["crop"].unique()[:3]}
    r = allocate(agg, cur, fallow_ha=500, params=AllocParams(water_change=0.0))
    assert r["ok"], r
    assert r["land"]["used_ha"] <= r["land"]["total_ha"] + 1
    if "water" not in r["relaxed"]:
        assert r["water"]["after_mcm"] <= r["water"]["before_mcm"] + 0.01
    assert r["income"]["after_cr"] >= r["income"]["before_cr"] - 1e-6   # today's mix is always feasible


def test_pilot_drives_fao56():
    """Mandya pilot (if imported): measured ET0 replaces Blaney-Criddle in the satellite months."""
    from krishi import pilot as P
    from krishi.scoring.fao56 import FAO56Scorer
    pl = P.get("karnataka", "mandya")
    if pl is None:
        return
    s = FAO56Scorer()
    s.et0_obs, s.lat = pl.et0_by_month(), 12.5
    et0, has = s.et0(np.array([25.0, 25.0]), np.array([2, 8]))
    assert has[0] and not has[1] and abs(et0[0] - pl.et0_by_month()[2]) < 1e-9
    cur, fallow, other = pl.land_current()
    assert cur.get("Ragi", 0) > 0 and fallow > 0 and "Sugarcane" in other


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok ", name)
