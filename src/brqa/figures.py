"""Figures for the README, drawn from the build outputs.

    python -m brqa.figures

Writes a light and a dark version of each figure to docs/img, so the README can
show the one that matches the reader's GitHub theme.
"""
from __future__ import annotations

import sys

import geopandas as gpd
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import Patch, PathPatch, Rectangle  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402

from brqa.config import AREA, PROCESSED, ROOT  # noqa: E402

IMG = ROOT / "docs" / "img"

# One blue ramp for magnitude. Light mode runs light to dark; dark mode flips the
# anchor so the smallest values recede into the dark surface. The five steps in each
# mode were checked for even lightness gaps and contrast with the surface.
RAMP = {100: "#cce3fd", 150: "#b6d5f8", 200: "#9dc8f7", 250: "#84b9f3", 300: "#6aabf1",
        350: "#519ced", 400: "#338ced", 450: "#257de0", 500: "#2370cd", 550: "#1b64be",
        600: "#1757ac", 650: "#0f4a96", 700: "#0e3d7e"}

THEMES = {
    "light": {"surface": "#ffffff", "ink": "#191919", "ink2": "#666666", "grid": "#e7e7e7",
              "axis": "#c2c2c2", "water": "#eef1f4", "bar": "#257de0",
              "steps": [250, 350, 450, 550, 700]},
    "dark": {"surface": "#191919", "ink": "#efefef", "ink2": "#9c9c9c", "grid": "#303030",
             "axis": "#474747", "water": "#24282d", "bar": "#338ced",
             "steps": [650, 500, 400, 300, 150]},
}

TAXA_CLASSES = [(0, 24), (25, 49), (50, 99), (100, 199), (200, None)]

PRECISION_ORDER = ["1 m", "10 m", "100 m", "1 km", "2 km (tetrad)", "10 km", "100 km",
                   "point, no uncertainty given"]
PRECISION_NAMES = {"100000 m": "100 km", "2 m": "point, no uncertainty given"}

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 10,
    "svg.hashsalt": "brqa",
})


def _save(fig, name: str, theme: str) -> None:
    IMG.mkdir(parents=True, exist_ok=True)
    # No software or date stamp, so an unchanged figure gives an unchanged file.
    fig.savefig(IMG / f"{name}_{theme}.png", dpi=200, facecolor=fig.get_facecolor(),
                metadata={"Software": None})
    plt.close(fig)


def _class_of(v: int) -> int:
    for i, (lo, hi) in enumerate(TAXA_CLASSES):
        if v >= lo and (hi is None or v <= hi):
            return i
    raise ValueError(v)


def taxa_map(theme: str) -> None:
    t = THEMES[theme]
    gpkg = PROCESSED / "records_qa.gpkg"
    sq = gpd.read_file(gpkg, layer="squares_1km")
    full = gpd.read_file(gpkg, layer="area_boundary")
    land = gpd.read_file(gpkg, layer="area_land")
    water = full.geometry.union_all().difference(land.geometry.union_all())

    colours = [RAMP[s] for s in t["steps"]]
    sq["cls"] = sq["taxa"].astype(int).map(_class_of)

    fig, ax = plt.subplots(figsize=(7.2, 7.0), facecolor=t["surface"])
    fig.subplots_adjust(left=0.03, right=0.97, top=0.80, bottom=0.08)
    ax.set_facecolor(t["surface"])

    gpd.GeoSeries([water], crs=27700).plot(ax=ax, color=t["water"], linewidth=0, zorder=1)
    # A thin surface-coloured edge keeps neighbouring squares apart.
    sq.plot(ax=ax, color=[colours[c] for c in sq["cls"]], edgecolor=t["surface"],
            linewidth=1.2, zorder=2)
    full.boundary.plot(ax=ax, color=t["ink2"], linewidth=0.9, linestyle=(0, (4, 3)), zorder=3)
    land.boundary.plot(ax=ax, color=t["ink"], linewidth=1.3, zorder=4)

    xmin, ymin, xmax, ymax = sq.total_bounds

    # Label only the richest square, from clear space east of the map.
    top = sq.sort_values("taxa", ascending=False).iloc[0]
    gpd.GeoSeries([top.geometry], crs=27700).boundary.plot(ax=ax, color=t["ink"], linewidth=1.6, zorder=5)
    c = top.geometry.centroid
    ax.annotate(f"{top['grid_ref']}\n{int(top['taxa'])} taxa,\n{int(top['records']):,} records",
                xy=(c.x, c.y), xytext=(xmax + 300, c.y + 1300), color=t["ink"], fontsize=10.5,
                ha="left", va="center", zorder=6,
                arrowprops={"arrowstyle": "-", "color": t["ink2"], "linewidth": 0.8,
                            "shrinkA": 2, "shrinkB": 0})
    w = water.representative_point()
    ax.annotate("Orwell estuary", xy=(w.x, w.y), xytext=(xmax - 900, ymin - 350), color=t["ink2"],
                fontsize=10, ha="left", va="center", style="italic", zorder=6,
                arrowprops={"arrowstyle": "-", "color": t["ink2"], "linewidth": 0.8,
                            "shrinkA": 2, "shrinkB": 0})

    pad = 600
    ax.set_xlim(xmin - pad, xmax + 3300)
    ax.set_ylim(ymin - pad, ymax + pad)
    ax.set_aspect("equal")
    ax.set_axis_off()

    # 1 km scale bar and north arrow, bottom left.
    x0, y0 = xmin - pad + 300, ymin - pad + 300
    ax.add_patch(Rectangle((x0, y0), 1000, 90, color=t["ink"], linewidth=0, zorder=7))
    ax.text(x0 + 500, y0 + 230, "1 km", color=t["ink"], fontsize=10, ha="center", zorder=7)
    ax.annotate("N", xy=(x0 + 1600, y0 + 900), xytext=(x0 + 1600, y0 + 150), color=t["ink"],
                fontsize=10.5, ha="center", fontweight="bold", zorder=7,
                arrowprops={"arrowstyle": "-|>", "color": t["ink"], "linewidth": 1})

    labels = [f"{lo}-{hi}" if hi is not None else f"{lo}+" for lo, hi in TAXA_CLASSES]
    handles = [Patch(facecolor=col, edgecolor="none", label=lab) for col, lab in zip(colours, labels)]
    handles.append(plt.Line2D([], [], color=t["ink"], linewidth=1.3, label="Borough, land"))
    handles.append(plt.Line2D([], [], color=t["ink2"], linewidth=0.9, linestyle=(0, (4, 3)),
                              label="Borough, with estuary"))
    leg = ax.legend(handles=handles, title="Taxa per 1 km square", loc="upper right",
                    bbox_to_anchor=(1.0, 1.0), frameon=False, fontsize=10, title_fontsize=10.5,
                    labelcolor=t["ink2"], handlelength=1.6, handleheight=1.0)
    leg.get_title().set_color(t["ink"])
    leg.set_zorder(8)

    n_rec = int(sq["records"].sum())
    fig.text(0.03, 0.955, "Taxa recorded per 1 km square, Ipswich Borough",
             color=t["ink"], fontsize=15, fontweight="bold", ha="left")
    fig.text(0.03, 0.915,
             f"{len(sq)} squares, {n_rec:,} records placed to 1 km or better, {AREA['first_year']} onwards.\n"
             "The counts show recording effort as much as wildlife:\na square with few taxa may simply be under-recorded.",
             color=t["ink2"], fontsize=10.5, ha="left", va="top", linespacing=1.4)
    fig.text(0.03, 0.035,
             "Records: NBN Atlas and its data providers. Boundaries: ONS, contains OS data "
             "© Crown copyright and database right 2024.",
             color=t["ink2"], fontsize=7.5, ha="left")
    _save(fig, "taxa_per_square", theme)


def _bar(ax, y: float, width: float, height: float, colour: str, radius_px: float = 4) -> None:
    """A horizontal bar with square corners on the baseline and rounded corners at the value end."""
    if width <= 0:
        return
    to_px = ax.transData.transform
    (x0p, y0p), (x1p, y1p) = to_px((0, 0)), to_px((1, 1))
    rx = min(radius_px / abs(x1p - x0p), width / 2)
    ry = min(radius_px / abs(y1p - y0p), height / 2)
    b, tp = y - height / 2, y + height / 2
    k = 0.5523  # Bezier constant for a quarter circle
    verts = [(0, b), (width - rx, b),
             (width - rx + k * rx, b), (width, b + ry - k * ry), (width, b + ry),
             (width, tp - ry),
             (width, tp - ry + k * ry), (width - rx + k * rx, tp), (width - rx, tp),
             (0, tp), (0, b)]
    codes = [MPath.MOVETO, MPath.LINETO, MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO,
             MPath.CURVE4, MPath.CURVE4, MPath.CURVE4, MPath.LINETO, MPath.CLOSEPOLY]
    ax.add_patch(PathPatch(MPath(verts, codes), facecolor=colour, edgecolor="none", zorder=3))


def precision_chart(theme: str) -> None:
    t = THEMES[theme]
    prec = pd.read_csv(PROCESSED / "records_checked.csv.gz", usecols=["precision"])["precision"]
    counts = prec.replace(PRECISION_NAMES).value_counts()
    total = int(counts.sum())
    order = [k for k in PRECISION_ORDER if k in counts.index] + \
            [k for k in counts.index if k not in PRECISION_ORDER]
    vals = [int(counts[k]) for k in order]

    fig, ax = plt.subplots(figsize=(7.2, 4.3), facecolor=t["surface"])
    fig.subplots_adjust(left=0.31, right=0.83, top=0.77, bottom=0.06)
    ax.set_facecolor(t["surface"])
    ys = list(range(len(order)))[::-1]
    ax.set_xlim(0, max(vals) * 1.02)
    ax.set_ylim(-0.6, len(order) - 0.4)
    for y, v in zip(ys, vals):
        _bar(ax, y, v, 0.62, t["bar"])
        ax.text(v + max(vals) * 0.012, y, f"{v:,}  ({v / total:.1%})", va="center", ha="left",
                color=t["ink2"], fontsize=10.5, zorder=4, clip_on=False)
    ax.set_yticks(ys)
    ax.set_yticklabels(order, color=t["ink"], fontsize=10.5)
    ax.tick_params(axis="y", length=0, pad=6)
    ax.set_xticks([])
    for side in ("top", "right", "bottom"):
        ax.spines[side].set_visible(False)
    ax.spines["left"].set_color(t["axis"])

    fig.text(0.03, 0.93, "Most records are placed only to a 1 km square",
             color=t["ink"], fontsize=15, fontweight="bold", ha="left")
    fig.text(0.03, 0.86, f"All {total:,} records by the size of their grid square, finest first",
             color=t["ink2"], fontsize=10.5, ha="left")
    _save(fig, "precision", theme)


def main() -> int:
    for theme in THEMES:
        taxa_map(theme)
        precision_chart(theme)
    print(f"Figures written to {IMG}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
