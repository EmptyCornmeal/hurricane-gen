"""Track perturbation utilities."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from hurricane_model.utils import equirectangular_xy_km, xy_km_to_latlon


def _closest_point_index(coords: list[list[float]], target_point: tuple[float, float]) -> int:
    lat0, lon0 = target_point
    distances = []
    for idx, (lon, lat) in enumerate(coords):
        x, y = equirectangular_xy_km(lat, lon, lat0, lon0)
        distances.append((x * x + y * y, idx))
    distances.sort(key=lambda item: item[0])
    return distances[0][1]


def _rotate(coords: list[list[float]], pivot: tuple[float, float], angle_deg: float) -> list[list[float]]:
    lat0, lon0 = pivot
    angle = np.deg2rad(angle_deg)
    cos_a = np.cos(angle)
    sin_a = np.sin(angle)

    rotated: list[list[float]] = []
    for lon, lat in coords:
        x, y = equirectangular_xy_km(lat, lon, lat0, lon0)
        xr = x * cos_a - y * sin_a
        yr = x * sin_a + y * cos_a
        lat_r, lon_r = xy_km_to_latlon(xr, yr, lat0, lon0)
        rotated.append([lon_r, lat_r])
    return rotated


def perturb_track(
    analog: dict[str, Any],
    target_point: tuple[float, float],
    rotation_max_deg: float,
    rng: np.random.Generator,
) -> pd.DataFrame:
    coords = [list(coord) for coord in analog.get("coords") or []]
    if not coords:
        raise ValueError("Analog track has no coordinates.")

    closest_idx = _closest_point_index(coords, target_point)
    target_lat, target_lon = target_point
    closest_lon, closest_lat = coords[closest_idx]

    lat_shift = target_lat - closest_lat
    lon_shift = target_lon - closest_lon
    shifted = [[lon + lon_shift, lat + lat_shift] for lon, lat in coords]

    angle = rng.uniform(-rotation_max_deg, rotation_max_deg)
    rotated = _rotate(shifted, target_point, angle)

    iso_times = analog.get("iso_time")
    times = iso_times if iso_times and len(iso_times) == len(rotated) else None
    vmax = analog.get("vmax") if analog.get("vmax") and len(analog.get("vmax")) == len(rotated) else None
    pmin = analog.get("pmin") if analog.get("pmin") and len(analog.get("pmin")) == len(rotated) else None

    data = {
        "lat": [lat for _, lat in rotated],
        "lon": [lon for lon, _ in rotated],
        "time_utc": times,
    }
    if vmax:
        data["vmax"] = vmax
    if pmin:
        data["pmin"] = pmin
    return pd.DataFrame(data)
