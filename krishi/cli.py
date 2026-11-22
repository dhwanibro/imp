"""Command-line interface.

  python crop_reco.py                                   # baseline: linear_trend + rule_based
  python crop_reco.py --weather-model ar_trend --scorer ml_yield
  python crop_reco.py --compare                         # every weather model x every scorer
  python crop_reco.py --list-models
"""
from __future__ import annotations

import argparse

import pandas as pd

from .config import OUT_DIR
from .msp import MissingMSPError
from .pipeline import forecast_bands, prepare
from .registry import SCORERS, WEATHER_MODELS
from .scoring import aggregate, best_option, best_per_month
from .weather import backtest


def _parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="KrishiSetu modular crop recommender")
    ap.add_argument("--csv", help="use a local CSV instead of downloading from Kaggle")
    ap.add_argument("--state")
    ap.add_argument("--district")
    ap.add_argument("--start", default=(pd.Timestamp.today() + pd.DateOffset(months=1)).strftime("%Y-%m"),
                    help="first forecast month, YYYY-MM (default: next month)")
    ap.add_argument("--horizon", type=int, default=8, help="months to forecast")
    ap.add_argument("--irrigation", type=float, default=350.0,
                    help="irrigation water available per crop season, mm")
    ap.add_argument("--precip-unit", default="auto", choices=["auto", "mm_day", "mm_month", "mm_season"])
    ap.add_argument("--msp-file", help="MSP datasheet (.xlsx/.csv); default: 'IMP MSP Datasheet.xlsx' in imp/")
    ap.add_argument("--msp-year", help="MSP marketing year to use, e.g. 2026-27 (default: latest in the sheet)")
    ap.add_argument("--weather-model", default="linear_trend", choices=WEATHER_MODELS.names())
    ap.add_argument("--scorer", default="rule_based", choices=SCORERS.names())
    ap.add_argument("--samples", type=int, default=100, help="forecast samples for probabilistic models")
    ap.add_argument("--min-prob", type=float, default=0.5,
                    help="a crop must be feasible in at least this share of samples to be recommended")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--compare", action="store_true", help="run every weather model x scorer and compare")
    ap.add_argument("--list-models", action="store_true")
    return ap


def _show(df: pd.DataFrame, cols: list) -> str:
    return df[[c for c in cols if c in df]].to_string(index=False)


def _make(name: str, prep):
    return lambda: WEATHER_MODELS.create(name, precip_mode=prep.precip_mode)


def _print_backtest(bt: dict) -> None:
    if bt:
        print("Backtest, last 3 years (dataset units):", {k: round(v, 2) for k, v in bt.items()})


def run_single(prep, args, start) -> None:
    make = _make(args.weather_model, prep)
    model = make().fit(prep.wctx)
    kind = f"probabilistic, {args.samples} samples" if model.probabilistic else "deterministic"
    print(f"\n### Weather model: {args.weather_model} ({kind}) | Scorer: {args.scorer}")
    print(f"Seasons modelled: {model.seasons}")
    _print_backtest(backtest(make, prep.wctx))

    central = model.predict(start, args.horizon)
    samples = model.sample(start, args.horizon, args.samples, args.seed)
    fc = forecast_bands(central, samples)
    print("\n=== Monthly weather forecast" + (" (p10-p90 bands across samples)" if len(samples) > 1 else "") + " ===")
    print(fc.drop(columns="month_num").to_string(index=False))

    scorer = SCORERS.create(args.scorer).fit(prep.sctx)
    if getattr(scorer, "metrics", None):
        print("ML yield model, held-out last 3 years:", {k: round(v, 3) for k, v in scorer.metrics.items()})
    agg = aggregate([scorer.evaluate(s) for s in samples])
    best, ok = best_option(agg, args.min_prob)

    prep.crops.to_csv(OUT_DIR / "crop_conditions.csv", index=False)
    fc.to_csv(OUT_DIR / "weather_forecast.csv", index=False)
    agg.to_csv(OUT_DIR / "crop_recommendations.csv", index=False)

    print("\n=== Top 10 crop x sowing-month options ===")
    print(_show(agg.head(10), ["crop", "sow", "harvest", "season_rain_mm", "water_need_mm", "p_feasible",
                               "temp_score", "grown_in", "yield_prior", "margin_pct", "exp_score", "score_p10"]))
    print(f"\n=== Best crop per sowing month (feasible in >= {args.min_prob:.0%} of samples) ===")
    pm = best_per_month(agg, args.min_prob)
    print(_show(pm, ["sow", "crop", "harvest", "exp_score", "p_feasible", "grown_in"]) if len(pm)
          else "No option reaches that feasibility probability - more irrigation or a longer horizon needed.")

    tag = "" if ok else "  (below the feasibility threshold - best of a bad lot)"
    print(f"\nRECOMMENDATION: {best['crop']}, sow {best['sow']}, harvest {best['harvest']}, "
          f"P(feasible) {best['p_feasible']:.0%}, expected score {best['exp_score']}{tag}")
    print(f"Outputs written to {OUT_DIR}")


def run_compare(prep, args, start) -> None:
    scorers = {}
    for n in SCORERS.names():
        try:
            scorers[n] = SCORERS.create(n).fit(prep.sctx)
        except MissingMSPError as e:
            print(f"Skipping scorer '{n}': {e}")
    rows = []
    for wname in WEATHER_MODELS.names():
        make = _make(wname, prep)
        model = make().fit(prep.wctx)
        bt = backtest(make, prep.wctx)
        samples = model.sample(start, args.horizon, args.samples, args.seed)
        for sname, scorer in scorers.items():
            agg = aggregate([scorer.evaluate(s) for s in samples])
            best, ok = best_option(agg, args.min_prob)
            rows.append({
                "weather_model": wname, "scorer": sname, "crop": best["crop"], "sow": best["sow"],
                "p_feasible": best["p_feasible"], "exp_score": best["exp_score"], "meets_threshold": ok,
                "temp_MAE": round(bt.get("temp_MAE", float("nan")), 2),
                "precip_MAE": round(bt.get("precip_MAE", float("nan")), 2),
                "precip_cov80": round(bt.get("precip_cov80", float("nan")), 2),
            })
    res = pd.DataFrame(rows)
    res.to_csv(OUT_DIR / "model_comparison.csv", index=False)
    print("\n=== Model comparison (backtest MAE in dataset units; cov80 should be near 0.8) ===")
    print(res.to_string(index=False))
    picks = res.groupby("crop").size().sort_values(ascending=False)
    print("\nCrops chosen across combinations:", {k: int(v) for k, v in picks.items()})


def main(argv=None) -> None:
    args = _parser().parse_args(argv)
    if args.list_models:
        print("weather models:", WEATHER_MODELS.names())
        print("scorers       :", SCORERS.names())
        return
    OUT_DIR.mkdir(exist_ok=True)
    prep = prepare(args.csv, args.state, args.district, args.precip_unit, args.irrigation,
                   msp_file=args.msp_file, msp_year=args.msp_year)
    start = pd.Timestamp(args.start + "-01")
    (run_compare if args.compare else run_single)(prep, args, start)


if __name__ == "__main__":
    main()
