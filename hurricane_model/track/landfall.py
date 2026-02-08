"""Landfall detection."""

from __future__ import annotations

import pandas as pd
from shapely.geometry import Point


def detect_landfall(track: pd.DataFrame, land_geom) -> tuple[int, list[bool]]:
    land_flags = []
    for _, row in track.iterrows():
        point = Point(row["lon"], row["lat"])
        land_flags.append(bool(land_geom.contains(point)))

    landfall_index = 0
    for idx in range(1, len(land_flags)):
        if land_flags[idx] and not land_flags[idx - 1]:
            landfall_index = idx
            break
    else:
        landfall_index = int(len(land_flags) / 2) if land_flags else 0
        if land_flags:
            land_flags[landfall_index] = True

    return landfall_index, land_flags
