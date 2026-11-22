"""Import the Mandya satellite pilot from the BAH2026 (CropVision) project.

    python tools/import_bah2026.py ../BAH2026/crop_advisory_ai

Reads CropVision's generated artifacts (it does NOT need Earth Engine or the raw cube):
    maps/stats.json          district roll-up, crop areas, 23 x 8-day water balance
    maps/base_map.png        district base map
    maps/layers/*.png        map overlays (all 437 x 375, pixel-aligned with the base map)

and writes a compact, self-contained copy into imp/data/mandya/:
    pilot.json               everything KrishiSetu uses (see krishi/pilot.py)
    base_map.png, layers/*.png

Re-run it whenever CropVision regenerates its maps.
"""
from __future__ import annotations

import json
import shutil
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "mandya"

# CropVision layer key -> file name; only layers that tell a policy story.
LAYERS = ["crop_sourced", "crop_ml", "stress", "urgency", "deficit", "rec", "rain", "ndvi", "lulc", "water"]

# CropVision crop classes -> KrishiSetu crop names (None = not a KrishiSetu crop)
CLASS_MAP = {"Paddy": "Rice", "Ragi/Millet": "Ragi", "Ragi/Other": "Ragi", "Maize": "Maize",
             "Sugarcane": None, "Coconut": None, "Fallow": None}

# National programme alignment, copied from BAH2026/ui_latest/programmes.py (CropVision team).
PROGRAMMES = [
    {"abbr": "PMKSY", "name": "Pradhan Mantri Krishi Sinchayee Yojana",
     "focus": "Irrigation coverage and water-use efficiency: \"Har Khet Ko Pani\", \"Per Drop More Crop\".",
     "uses": "Per-period water ledger: crop demand (ETc), rain supplied, and the unmet deficit, per pixel."},
    {"abbr": "PMFBY", "name": "Pradhan Mantri Fasal Bima Yojana",
     "focus": "Crop insurance: sowing confirmation, mid-season adversity, yield-loss assessment.",
     "uses": "What was sown (crop map) and whether a water-stress adversity was real and how long it ran."},
    {"abbr": "NMSA", "name": "National Mission for Sustainable Agriculture",
     "focus": "Climate resilience, soil health and water conservation in rainfed and command areas.",
     "uses": "Stress read against the crop's growth stage, and the season water balance."},
    {"abbr": "DAM", "name": "Digital Agriculture Mission",
     "focus": "Digital public infrastructure: georeferenced, queryable farm intelligence.",
     "uses": "Pixel-level crop and stress records that can be served by coordinate."},
]


def main(src: Path) -> None:
    stats = json.loads((src / "maps" / "stats.json").read_text())
    meta = stats["meta"]
    agri_px = stats["crop_sourced"]["agri_pixels"]
    cell_ha = meta["cell_ha"]

    # ---- 8-day periods -> calendar months (by period centre) -------------------
    months = defaultdict(list)
    for p in stats["temporal"]["periods"]:
        c = date.fromisoformat(p["center"])
        months[(c.year, c.month)].append(p)
    monthly = []
    for (y, m), ps in sorted(months.items()):
        hi = sum(p["urgency"]["High"]["pixels"] + p["urgency"]["Critical"]["pixels"] for p in ps) / len(ps)
        crit = sum(p["urgency"]["Critical"]["pixels"] for p in ps) / len(ps)
        monthly.append({
            "year": y, "month_num": m, "label": date(y, m, 1).strftime("%b %Y"), "periods": len(ps),
            "rain_mm": round(sum(p["rain_mean_mm"] for p in ps), 1),
            "etc_mm": round(sum(p["etc_mean_mm"] for p in ps), 1),
            "deficit_mm": round(sum(p["deficit_mean_mm"] for p in ps), 1),
            "rec_mm": round(sum(p["rec_mean_mm"] for p in ps), 1),
            "stress": round(sum(p["stress_mean"] for p in ps) / len(ps), 3),
            "et0_mm_day": round(sum(p["et0_mean_mm_day"] for p in ps) / len(ps), 2),
            "soil_m3m3": round(sum(p["soil_mean_m3m3"] for p in ps) / len(ps), 3),
            # urgency shares are re-based on cropland (CropVision reports them over the whole grid)
            "high_or_critical_pct": round(100 * hi / agri_px, 1),
            "critical_pct": round(100 * crit / agri_px, 1),
        })

    periods = [{"label": p["label"], "start": p["start"], "end": p["end"],
                "rain_mm": p["rain_mean_mm"], "etc_mm": p["etc_mean_mm"], "deficit_mm": p["deficit_mean_mm"],
                "stress": p["stress_mean"],
                "critical_pct": round(100 * p["urgency"]["Critical"]["pixels"] / agri_px, 1)}
               for p in stats["temporal"]["periods"]]

    def classes(key):
        return [{"name": k, "krishi_crop": CLASS_MAP.get(k),
                 "area_ha": v["area_ha"], "pct": v["percent_of_agri"]}
                for k, v in stats[key]["distribution"].items()]

    layers = []
    for l in stats["layers"]:
        if l["key"] in LAYERS and not l.get("temporal") and l["key"] not in {x["key"] for x in layers}:
            layers.append({k: l[k] for k in ("key", "file", "name", "kind", "cmap", "classes", "legend") if k in l})

    mlm = stats.get("ml_metrics", {})
    pilot = {
        "source": {
            "project": "CropVision (BAH2026)", "district": meta["district"], "season": meta["season"],
            "reference_date": meta["reference_date"], "resolution_m": meta["resolution_m"],
            "grid": meta["grid"], "cell_ha": cell_ha, "cropland_ha": stats["crop_sourced"]["agri_ha"],
            "sources": stats["sources"],
        },
        "land": {"sourced": classes("crop_sourced"), "ml": classes("crop_ml"),
                 "label_note": "Crop classes from ESA WorldCereal 2021 + WorldCover 2021; "
                               "the ML map is a Random Forest trained on those labels."},
        "monthly": monthly,
        "periods": periods,
        "season": {
            "rain_mm": round(sum(p["rain_mm"] for p in periods), 1),
            "etc_mm": round(sum(p["etc_mm"] for p in periods), 1),
            "deficit_mm": round(sum(p["deficit_mm"] for p in periods), 1),
            "mean_stress": stats["stress"]["mean"],
            "critical_periods": sum(1 for p in periods if p["critical_pct"] >= 50),
            "n_periods": len(periods),
        },
        "growth": stats.get("growth", []),
        "ml": {"accuracy": mlm.get("random_forest", {}).get("accuracy"),
               "f1": mlm.get("random_forest", {}).get("f1_weighted"),
               "agreement": mlm.get("rf_agreement_with_labels"), "label_source": mlm.get("label_source")},
        "layers": layers,
        "programmes": PROGRAMMES,
    }

    (OUT / "layers").mkdir(parents=True, exist_ok=True)
    (OUT / "pilot.json").write_text(json.dumps(pilot, indent=1))
    shutil.copy2(src / "maps" / "base_map.png", OUT / "base_map.png")
    for l in layers:
        shutil.copy2(src / "maps" / "layers" / l["file"], OUT / "layers" / l["file"])
    print(f"Wrote {OUT / 'pilot.json'} and {len(layers)} layers. "
          f"{len(monthly)} months, cropland {pilot['source']['cropland_ha']:,.0f} ha.")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else ROOT.parent / "BAH2026" / "crop_advisory_ai"))
