"""MSP (minimum support price) data: loads the team's MSP datasheet and maps it onto the
model's crops. Used by the `economic` scorer (krishi/scoring/economic.py).

The sheet (IMP MSP Datasheet.xlsx) has one row per (marketing year, crop): projected A2+FL and
C2 cost of cultivation, recommended MSP and announced MSP, all in Rs per quintal. Notes:

- The data is on "Sheet1"; "Sheet2" only defines which cost components A2, A2+FL and C2 include.
  The loader finds the right sheet by its "Announced MSP" column, so sheet order does not matter.
- "-" placeholders become NaN.
- Variety rows (Paddy Common / Grade A, Jowar Hybrid / Maldandi, Cotton Medium / Long staple) are
  collapsed to one row per model crop: the BASE variety, i.e. the lowest announced MSP.
- The sheet has no rabi crops yet. Wheat, Gram and Mustard therefore have no MSP; Potato and Onion
  have no MSP at all. To add rabi crops, append rows in the same format (crop named "Wheat",
  "Gram", "Rapeseed & Mustard", ...) and they are picked up automatically via MSP_ALIASES.
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from .config import MSP_FILE


class MissingMSPError(FileNotFoundError):
    """The MSP datasheet is needed (economic scorer) but was not found."""


# Model crop -> lower-case substrings of the sheet's crop names ("=" prefix = exact match).
MSP_ALIASES = {
    "Rice": ["paddy", "rice"],
    "Wheat": ["wheat"],
    "Maize": ["maize"],
    "Bajra": ["bajra"],
    "Jowar": ["jowar", "sorghum"],
    "Ragi": ["ragi"],
    "Gram": ["=gram", "chana"],
    "Tur": ["arhar", "=tur"],
    "Moong": ["moong"],
    "Urad": ["urad"],
    "Groundnut": ["groundnut"],
    "Soyabean": ["soybean", "soyabean", "soya"],
    "Sunflower": ["sunflower"],
    "Cotton": ["cotton"],
    "Mustard": ["mustard", "rapeseed"],
    "Sesamum": ["sesamum", "sesame"],
}


def _norm(s) -> str:
    return str(s).replace("\u2082", "2").strip().lower()      # C-subscript-2 -> c2


def _find(cols, *must, none=()):
    for c in cols:
        n = _norm(c)
        if all(m in n for m in must) and not any(x in n for x in none):
            return c
    return None


def _year_start(x):
    """'2026-27' (any dash) or 2026 -> 2026."""
    m = re.search(r"(\d{4})", str(x))
    return int(m.group(1)) if m else None


def _matches(name: str, aliases) -> bool:
    name = _norm(name)
    return any((a.startswith("=") and name == a[1:]) or (not a.startswith("=") and a in name)
               for a in aliases)


def _read_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        frames = {path.name: pd.read_csv(path)}
    else:
        frames = pd.read_excel(path, sheet_name=None)         # data is not on the first sheet
    for df in frames.values():
        if any("announced" in _norm(c) for c in df.columns):
            return df
    raise ValueError(f"No sheet in {path.name} has an 'Announced MSP' column.")


def load_msp(path=None, year=None) -> pd.DataFrame:
    """One row per model crop for one marketing year (default: the latest in the sheet).

    Index: model crop key (e.g. "Rice"). Columns: msp_rs_q (announced MSP), a2fl_rs_q, c2_rs_q
    (projected costs, NaN if missing), margin_c2 (= MSP / C2 - 1), sheet_crop (the row used),
    msp_year (label, e.g. "2026-27")."""
    path = Path(path) if path else MSP_FILE
    if not path.exists():
        raise MissingMSPError(f"MSP file not found: {path}")
    raw = _read_table(path)
    cols = list(raw.columns)
    c_year, c_crop = _find(cols, "year"), _find(cols, "crop", none=("categ",))
    c_msp = _find(cols, "announced")
    c_a2, c_c2 = _find(cols, "a2", "fl", "projected"), _find(cols, "c2", "projected")
    if None in (c_year, c_crop, c_msp):
        raise ValueError(f"Could not find Year / Crop / Announced MSP columns. Columns: {cols}")

    df = pd.DataFrame({
        "year": raw[c_year].map(_year_start),
        "label": raw[c_year].astype(str).str.strip(),
        "sheet_crop": raw[c_crop].astype(str).str.strip(),
        "msp": pd.to_numeric(raw[c_msp], errors="coerce"),
        "a2fl": pd.to_numeric(raw[c_a2], errors="coerce") if c_a2 else float("nan"),
        "c2": pd.to_numeric(raw[c_c2], errors="coerce") if c_c2 else float("nan"),
    }).dropna(subset=["year", "msp"])

    avail = sorted(df["year"].unique())
    y = _year_start(year) if year is not None else avail[-1]
    if y not in avail:
        raise ValueError(f"MSP year {year!r} is not in the sheet. Available start years: {avail}")
    d = df[df["year"] == y]

    rows = []
    for crop, aliases in MSP_ALIASES.items():
        hits = d[d["sheet_crop"].map(lambda n: _matches(n, aliases))]
        if hits.empty:
            continue
        r = hits.sort_values("msp").iloc[0]                    # base variety = lowest MSP
        rows.append({"crop": crop, "msp_rs_q": float(r["msp"]), "a2fl_rs_q": r["a2fl"],
                     "c2_rs_q": r["c2"], "sheet_crop": r["sheet_crop"], "msp_year": r["label"]})
    if not rows:
        raise ValueError(f"No crop in the MSP sheet for {y} matched a model crop.")
    out = pd.DataFrame(rows).set_index("crop")
    out["margin_c2"] = out["msp_rs_q"] / out["c2_rs_q"] - 1
    return out


def msp_summary(msp: pd.DataFrame, crop_names) -> str:
    names = list(crop_names)
    missing = [c for c in names if c not in msp.index]
    return (f"MSP data: {msp['msp_year'].iloc[0]}, {len(msp)} of {len(names)} model crops priced"
            + (f" (no MSP for: {', '.join(missing)})" if missing else ""))
