"""Read and summarise a GeoTIFF (default: rabi_2023_24_8day_r0c1_s1.tif in this folder).

    pip install rasterio numpy
    python read_tif.py                       # summary of the default file
    python read_tif.py path/to/other.tif     # summary of another file

Or import it:
    from read_tif import load_tif
    data, meta = load_tif()                  # data: (bands, height, width) float32, invalid -> NaN
"""
import sys
from pathlib import Path

import numpy as np
import rasterio

DEFAULT_TIF = Path(__file__).resolve().parent / "rabi_2023_24_8day_r0c1_s1.tif"


def load_tif(path=DEFAULT_TIF):
    """Return (data, meta). data has shape (bands, height, width); nodata/inf become NaN."""
    with rasterio.open(path) as ds:
        data = ds.read().astype("float32")
        meta = {
            "path": str(path),
            "bands": ds.count,
            "height": ds.height,
            "width": ds.width,
            "dtypes": sorted(set(ds.dtypes)),
            "crs": ds.crs.to_string() if ds.crs else None,
            "transform": ds.transform,
            "bounds": ds.bounds,
            "pixel_size": ds.res,
            "nodata": ds.nodata,
            "band_descriptions": list(ds.descriptions),
            "tags": ds.tags(),
        }
    # nodata here is -inf, so mask every non-finite value
    data[~np.isfinite(data)] = np.nan
    return data, meta


def summarise(path=DEFAULT_TIF, n_bands_preview=5):
    data, meta = load_tif(path)

    print(f"File        : {meta['path']}")
    print(f"Shape       : {meta['bands']} bands x {meta['height']} rows x {meta['width']} cols")
    print(f"Dtype       : {', '.join(meta['dtypes'])}")
    print(f"CRS         : {meta['crs']}")
    print(f"Pixel size  : {meta['pixel_size']}")
    print(f"Bounds      : {meta['bounds']}")
    print(f"Nodata      : {meta['nodata']}")
    if any(meta["band_descriptions"]):
        print(f"Band names  : {meta['band_descriptions']}")
    if meta["tags"]:
        print(f"Tags        : {meta['tags']}")

    valid = np.isfinite(data)
    print(f"\nValid pixels: {valid.sum():,} / {data.size:,} ({100 * valid.mean():.1f}%)")
    if valid.any():
        print(f"Value range : {np.nanmin(data):.4g} to {np.nanmax(data):.4g}")
        print(f"Mean / std  : {np.nanmean(data):.4g} / {np.nanstd(data):.4g}")

    print(f"\nPer-band stats (first {n_bands_preview} bands):")
    print(f"{'band':>5} {'valid%':>7} {'min':>12} {'mean':>12} {'max':>12}")
    for i in range(min(n_bands_preview, data.shape[0])):
        b = data[i]
        ok = np.isfinite(b)
        if ok.any():
            print(f"{i + 1:>5} {100 * ok.mean():>6.1f}% {np.nanmin(b):>12.4g} "
                  f"{np.nanmean(b):>12.4g} {np.nanmax(b):>12.4g}")
        else:
            print(f"{i + 1:>5} {0:>6.1f}% {'all nodata':>38}")

    return data, meta


if __name__ == "__main__":
    summarise(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_TIF)
