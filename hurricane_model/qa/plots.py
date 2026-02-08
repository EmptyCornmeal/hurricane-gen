"""QA plotting utilities for scenario outputs."""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
import matplotlib.dates as mdates
from matplotlib.patches import Patch
import pandas as pd
from shapely.geometry import LineString


_CATEGORY_COLORS = {
    0: "#4f6d7a",
    1: "#7c9f45",
    2: "#f0b429",
    3: "#d98324",
    4: "#c0392b",
    5: "#7f1d1d",
}


def _ensure_parent(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)


def _extract_land_geometry(land_geometry):
    if hasattr(land_geometry, "context"):
        return land_geometry.context
    return land_geometry


def _iter_boundary_lines(geometry) -> Iterable[LineString]:
    if geometry is None:
        return []
    boundary = geometry.boundary
    if hasattr(boundary, "geoms"):
        return boundary.geoms
    return [boundary]


def _build_line_collection(track_df: pd.DataFrame) -> LineCollection:
    coords = list(zip(track_df["lon"], track_df["lat"]))
    segments = [coords[i : i + 2] for i in range(len(coords) - 1)]
    if not segments:
        return LineCollection([])
    cats = track_df["hur_cat"].to_numpy()[:-1]
    colors = [_CATEGORY_COLORS.get(int(cat), "#4f6d7a") for cat in cats]
    return LineCollection(segments, colors=colors, linewidths=2.0)


def plot_track_map(
    track_df: pd.DataFrame,
    land_geometry,
    landfall_point: tuple[float, float],
    output_path: Path,
) -> None:
    """
    Create map showing:
    - Coastline outline
    - Full track line (color-coded by category)
    - Landfall point marker with timestamp
    - Category legend

    Save as PNG to output_path
    """
    _ensure_parent(output_path)

    fig, ax = plt.subplots(figsize=(8, 6))
    geometry = _extract_land_geometry(land_geometry)
    for line in _iter_boundary_lines(geometry):
        if not line.is_empty:
            x, y = line.xy
            ax.plot(x, y, color="#9aa0a6", linewidth=0.6)

    line_collection = _build_line_collection(track_df)
    ax.add_collection(line_collection)

    if "landfall_flag" in track_df.columns and track_df["landfall_flag"].any():
        landfall_idx = int(track_df.index[track_df["landfall_flag"]][0])
        landfall_lat = float(track_df.loc[landfall_idx, "lat"])
        landfall_lon = float(track_df.loc[landfall_idx, "lon"])
        landfall_time = track_df.loc[landfall_idx, "time_utc"]
    else:
        landfall_lat, landfall_lon = landfall_point
        landfall_time = "landfall"

    ax.scatter([landfall_lon], [landfall_lat], color="#111111", s=35, zorder=5)
    ax.annotate(
        f"Landfall\n{landfall_time}",
        xy=(landfall_lon, landfall_lat),
        xytext=(6, 6),
        textcoords="offset points",
        fontsize=8,
        color="#111111",
    )

    ax.set_xlabel("Longitude")
    ax.set_ylabel("Latitude")
    ax.set_title("Hurricane Track (Category Colored)")
    ax.autoscale()
    ax.set_aspect("equal", adjustable="box")

    legend_items = [
        Patch(color=_CATEGORY_COLORS[0], label="TD/TS"),
        Patch(color=_CATEGORY_COLORS[1], label="Cat 1"),
        Patch(color=_CATEGORY_COLORS[2], label="Cat 2"),
        Patch(color=_CATEGORY_COLORS[3], label="Cat 3"),
        Patch(color=_CATEGORY_COLORS[4], label="Cat 4"),
        Patch(color=_CATEGORY_COLORS[5], label="Cat 5"),
    ]
    ax.legend(handles=legend_items, loc="best", fontsize=8)

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def plot_intensity_timeseries(track_df: pd.DataFrame, output_path: Path) -> None:
    """
    Create dual-panel plot:
    - Top: vmax_kt vs time
    - Bottom: pmin_mb vs time
    - Mark landfall with vertical line
    - Color-code by category

    Save as PNG to output_path
    """
    _ensure_parent(output_path)

    times = pd.to_datetime(track_df["time_utc"], utc=True, errors="coerce")
    time_nums = mdates.date2num(times.dt.to_pydatetime())
    vmax = track_df["vmax_kt"].to_numpy()
    pmin = track_df["pmin_mb"].to_numpy()
    cats = track_df["hur_cat"].to_numpy()

    fig, (ax_top, ax_bottom) = plt.subplots(2, 1, figsize=(9, 6), sharex=True)

    def build_segments(values):
        coords = list(zip(time_nums, values))
        segments = [coords[i : i + 2] for i in range(len(coords) - 1)]
        colors = [_CATEGORY_COLORS.get(int(cat), "#4f6d7a") for cat in cats[:-1]]
        return segments, colors

    vmax_segments, vmax_colors = build_segments(vmax)
    pmin_segments, pmin_colors = build_segments(pmin)

    ax_top.add_collection(LineCollection(vmax_segments, colors=vmax_colors, linewidths=2.0))
    ax_bottom.add_collection(LineCollection(pmin_segments, colors=pmin_colors, linewidths=2.0))

    if "landfall_flag" in track_df.columns and track_df["landfall_flag"].any():
        landfall_idx = int(track_df.index[track_df["landfall_flag"]][0])
        landfall_time = time_nums[landfall_idx]
        ax_top.axvline(landfall_time, color="#111111", linestyle="--", linewidth=1.0)
        ax_bottom.axvline(landfall_time, color="#111111", linestyle="--", linewidth=1.0)

    ax_top.set_ylabel("Vmax (kt)")
    ax_bottom.set_ylabel("Pmin (mb)")
    ax_bottom.set_xlabel("Time")
    ax_top.set_title("Intensity Time Series")

    ax_bottom.xaxis.set_major_locator(mdates.AutoDateLocator())
    ax_bottom.xaxis.set_major_formatter(mdates.ConciseDateFormatter(ax_bottom.xaxis.get_major_locator()))

    ax_top.autoscale()
    ax_bottom.autoscale()

    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
