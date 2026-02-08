"""Geometric swath generation for QA visualization."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

from shapely.geometry import LineString, mapping
from shapely.ops import transform

from hurricane_model.utils import equirectangular_xy_km, xy_km_to_latlon


def _sanitize_for_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _sanitize_for_json(val) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_for_json(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def create_geometric_swath(track_coords: list[tuple[float, float]], buffer_km: float = 75.0):
    """
    Create geometric buffer around track for QA visualization.

    Steps:
    1. Create LineString from track coordinates (EPSG:4326)
    2. Reproject to local equirectangular CRS (km)
    3. Buffer by buffer_km
    4. Reproject back to EPSG:4326
    5. Return as shapely polygon

    NOT a physical wind swath - just geometric corridor for visualization.
    """
    if len(track_coords) < 2:
        return None

    lons, lats = zip(*track_coords)
    lat0 = sum(lats) / len(lats)
    lon0 = sum(lons) / len(lons)

    def to_xy(x, y, z=None):
        x_km, y_km = equirectangular_xy_km(y, x, lat0, lon0)
        return x_km, y_km

    def to_lonlat(x, y, z=None):
        lat, lon = xy_km_to_latlon(x, y, lat0, lon0)
        return lon, lat

    line = LineString(track_coords)
    line_xy = transform(to_xy, line)
    swath_xy = line_xy.buffer(buffer_km)
    swath_ll = transform(to_lonlat, swath_xy)
    return swath_ll


def export_swath_geojson(swath_polygon, metadata: dict[str, Any], output_path: Path) -> None:
    """Export swath polygon as GeoJSON with scenario metadata."""
    if swath_polygon is None:
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)
    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": mapping(swath_polygon),
                "properties": _sanitize_for_json(metadata),
            }
        ],
    }
    output_path.write_text(json.dumps(_sanitize_for_json(geojson), indent=2), encoding="utf-8")
