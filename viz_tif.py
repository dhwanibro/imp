"""Visualise rabi_2023_24_8day_r0c1_s1.tif (uses load_tif from read_tif.py).

    pip install rasterio numpy matplotlib
    python viz_tif.py                    # 3 figures: coverage, band grid, per-band stats
    python viz_tif.py --bands 12 13 14   # grid of specific bands (1-based, like QGIS)
    python viz_tif.py --n 20             # grid of 20 evenly-spaced non-empty bands
    python viz_tif.py --no-show          # just save PNGs to output/

PNGs are saved to ./output/tif_*.png
"""
import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from read_tif import DEFAULT_TIF, load_tif

OUT_DIR = Path(__file__).resolve().parent / "output"


def band_stats(data):
    """Per-band valid-pixel count and mean (NaN where a band has no valid pixels)."""
    flat = data.reshape(data.shape[0], -1)
    ok = np.isfinite(flat)
    count = ok.sum(axis=1)
    total = np.where(ok, flat, 0).sum(axis=1)
    mean = np.where(count > 0, total / np.maximum(count, 1), np.nan)
    return count, mean


def plot_coverage(data, meta):
    """Where is there data? Map of how many bands are valid at each pixel."""
    ok = np.isfinite(data)
    n_valid = ok.sum(axis=0).astype(float)
    n_valid[n_valid == 0] = np.nan

    b = meta["bounds"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.8))

    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad("#e8e8e8")
    im = axes[0].imshow(n_valid, cmap=cmap, interpolation="nearest",
                        extent=(b.left, b.right, b.bottom, b.top))
    axes[0].set_title("Valid bands per pixel (grey = no data in any band)")
    axes[0].set_xlabel("Easting (m)")
    axes[0].set_ylabel("Northing (m)")
    axes[0].ticklabel_format(style="plain", useOffset=False)
    axes[0].tick_params(axis="x", rotation=30)
    fig.colorbar(im, ax=axes[0], label="# valid bands")

    axes[1].hist(n_valid[np.isfinite(n_valid)], bins=30, color="#3b6ea5")
    axes[1].set_title("Distribution of valid-band counts (pixels with data)")
    axes[1].set_xlabel("# valid bands")
    axes[1].set_ylabel("# pixels")

    fig.suptitle(f"{Path(meta['path']).name}  |  {meta['crs']}", fontsize=10)
    fig.tight_layout()
    return fig


def plot_band_grid(data, band_idx):
    """Grid of single-band maps, each stretched to its own 2-98 percentile."""
    n = len(band_idx)
    ncols = min(4, n)
    nrows = int(np.ceil(n / ncols))
    fig, axes = plt.subplots(nrows, ncols, figsize=(3.4 * ncols, 3.1 * nrows), squeeze=False)

    cmap = plt.get_cmap("viridis").copy()
    cmap.set_bad("#e8e8e8")

    for ax in axes.ravel():
        ax.axis("off")
    for ax, i in zip(axes.ravel(), band_idx):
        band = data[i]
        vmin, vmax = np.nanpercentile(band, [2, 98])
        im = ax.imshow(band, cmap=cmap, vmin=vmin, vmax=vmax, interpolation="nearest")
        ax.set_title(f"band {i + 1}  ({np.isfinite(band).sum():,} px)", fontsize=9)
        ax.axis("off")
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.02)

    fig.suptitle("Band maps (2-98th percentile stretch, grey = no data)", fontsize=11)
    fig.tight_layout()
    return fig


def plot_band_stats(data):
    """Valid pixel count and mean value for every band, so you can see the band layout."""
    count, mean = band_stats(data)
    x = np.arange(1, len(count) + 1)

    fig, axes = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    axes[0].bar(x, count, color="#3b6ea5")
    axes[0].set_ylabel("valid pixels")
    axes[0].set_title("Valid pixels per band")

    axes[1].plot(x, mean, marker="o", ms=3, lw=0.8, color="#b5472f")
    axes[1].set_yscale("symlog", linthresh=1)
    axes[1].set_ylabel("mean value (symlog)")
    axes[1].set_xlabel("band number (1-based)")
    axes[1].set_title("Mean value per band (gaps = band has no data)")

    fig.tight_layout()
    return fig


def pick_bands(data, n, explicit=None):
    if explicit:
        return [b - 1 for b in explicit if 1 <= b <= data.shape[0]]
    count, _ = band_stats(data)
    nonempty = np.flatnonzero(count > 0)
    if len(nonempty) <= n:
        return nonempty.tolist()
    return nonempty[np.linspace(0, len(nonempty) - 1, n).astype(int)].tolist()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("tif", nargs="?", default=DEFAULT_TIF)
    ap.add_argument("--bands", type=int, nargs="+", help="1-based band numbers for the grid")
    ap.add_argument("--n", type=int, default=12, help="number of bands in the grid (default 12)")
    ap.add_argument("--no-show", action="store_true", help="save PNGs without opening windows")
    args = ap.parse_args()

    data, meta = load_tif(args.tif)
    OUT_DIR.mkdir(exist_ok=True)

    figs = {
        "tif_coverage.png": plot_coverage(data, meta),
        "tif_band_grid.png": plot_band_grid(data, pick_bands(data, args.n, args.bands)),
        "tif_band_stats.png": plot_band_stats(data),
    }
    for name, fig in figs.items():
        fig.savefig(OUT_DIR / name, dpi=150, bbox_inches="tight")
        print(f"saved {OUT_DIR / name}")

    if not args.no_show:
        plt.show()


if __name__ == "__main__":
    main()
