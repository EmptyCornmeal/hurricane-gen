"""Analog track selection."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import numpy as np
from shapely.geometry import Point

from hurricane_model.utils import bearing_deg, haversine_km


def _track_months(track: dict[str, Any]) -> set[int]:
    months: set[int] = set()
    for time_str in track.get("iso_time") or []:
        try:
            dt = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
            months.add(dt.month)
        except ValueError:
            continue
    return months


def _genesis_month(track: dict[str, Any]) -> int | None:
    times = track.get("iso_time") or []
    if not times:
        return None
    try:
        dt = datetime.fromisoformat(times[0].replace("Z", "+00:00"))
        return dt.month
    except ValueError:
        return None


def _month_distance(month_a: int, month_b: int) -> int:
    diff = abs(month_a - month_b)
    return min(diff, 12 - diff)


def _extract_land_geom(land_geom):
    if land_geom is None:
        return None
    return land_geom.context if hasattr(land_geom, "context") else land_geom


def _kde_weight(
    lat: float,
    lon: float,
    genesis_lats: np.ndarray,
    genesis_lons: np.ndarray,
    sigma_km: float,
) -> float:
    if genesis_lats.size == 0:
        return 1.0
    lat1 = np.radians(lat)
    lon1 = np.radians(lon)
    lat2 = np.radians(genesis_lats)
    lon2 = np.radians(genesis_lons)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = np.sin(dlat / 2.0) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin(dlon / 2.0) ** 2
    d = 2.0 * 6371.0 * np.arcsin(np.sqrt(a))
    sigma = max(float(sigma_km), 1.0)
    weights = np.exp(-((d ** 2) / (2.0 * sigma ** 2)))
    return float(np.sum(weights))


def _closest_point_index(coords: list[list[float]], target_point: tuple[float, float]) -> int:
    lat0, lon0 = target_point
    distances = [haversine_km(lat, lon, lat0, lon0) for lon, lat in coords]
    return int(min(range(len(distances)), key=distances.__getitem__))


def _approach_bearing(coords: list[list[float]], closest_idx: int, window: int) -> float | None:
    if closest_idx < 1:
        return None
    start_idx = max(0, closest_idx - window)
    lon1, lat1 = coords[start_idx]
    lon2, lat2 = coords[closest_idx]
    return bearing_deg(lat1, lon1, lat2, lon2)


def _ocean_distance_km(
    coords: list[list[float]],
    closest_idx: int,
    land_geom,
    window: int,
) -> tuple[float, bool]:
    ocean_distance = 0.0
    start_idx = max(1, closest_idx - window)
    for idx in range(start_idx, closest_idx + 1):
        lon, lat = coords[idx]
        if land_geom.contains(Point(lon, lat)):
            return ocean_distance, False
        prev_lon, prev_lat = coords[idx - 1]
        ocean_distance += haversine_km(prev_lat, prev_lon, lat, lon)
    return ocean_distance, True


def select_analogs(
    tracks: list[dict[str, Any]],
    target_point: tuple[float, float],
    basin_filter: str | None,
    radius_km: float,
    landfall_datetime: datetime | None,
    land_geom,
    require_ocean_approach: bool,
    min_ocean_approach_km: float,
    approach_window_points: int,
    approach_bearing_min_deg: float,
    approach_bearing_max_deg: float,
    approach_region_box: dict[str, float] | None,
) -> list[dict[str, Any]]:
    lat0, lon0 = target_point
    month_filter = landfall_datetime.month if landfall_datetime else None

    candidates = []
    distance_filtered = 0
    bearing_filtered = 0
    ocean_filtered = 0
    for track in tracks:
        if basin_filter and track.get("basin") and track.get("basin") != basin_filter:
            continue

        if month_filter:
            months = _track_months(track)
            if months and month_filter not in months:
                continue

        coords = track.get("coords") or []
        if not coords:
            continue

        distances = [haversine_km(lat, lon, lat0, lon0) for lon, lat in coords]
        min_dist = min(distances)
        if min_dist > radius_km:
            continue

        distance_filtered += 1
        closest_idx = _closest_point_index(coords, target_point)
        bearing = _approach_bearing(coords, closest_idx, approach_window_points)
        bearing_ok = True

        if approach_region_box:
            lat_min = approach_region_box.get("lat_min", -90)
            lat_max = approach_region_box.get("lat_max", 90)
            lon_min = approach_region_box.get("lon_min", -180)
            lon_max = approach_region_box.get("lon_max", 180)
            in_box = lat_min <= lat0 <= lat_max and lon_min <= lon0 <= lon_max
            if in_box and bearing is not None:
                bearing_ok = approach_bearing_min_deg <= bearing <= approach_bearing_max_deg

        if not bearing_ok:
            bearing_filtered += 1
            continue

        ocean_distance, ocean_ok = _ocean_distance_km(coords, closest_idx, land_geom, approach_window_points)
        if require_ocean_approach and (not ocean_ok or ocean_distance < min_ocean_approach_km):
            ocean_filtered += 1
            continue

        track["_closest_idx"] = closest_idx
        track["_approach_bearing"] = bearing
        track["_ocean_distance_km"] = ocean_distance

        candidates.append((min_dist, track))

    print(f"  After distance filter: {distance_filtered} candidates")
    print(f"  After approach filter: {distance_filtered - bearing_filtered} candidates")
    print(f"  After ocean check: {distance_filtered - bearing_filtered - ocean_filtered} candidates")

    candidates.sort(key=lambda item: item[0])
    return [track for _, track in candidates]


def is_atlantic_approach(coords: list[list[float]], target_lat: float, target_lon: float) -> bool:
    """Check if a track approaches the target from the Atlantic (east side).

    For US East Coast targets (lon < -65), valid analogs must:
    1) Have their closest approach point east of the target.
    2) Be moving generally westward when approaching (if direction is available).
    """
    if not coords:
        return False

    target_point = (target_lat, target_lon)
    closest_idx = _closest_point_index(coords, target_point)
    closest_lon, closest_lat = coords[closest_idx]

    if target_lon < -65:
        if closest_lon <= target_lon:
            print(
                "    NO: Land approach: closest point at "
                f"{closest_lon:.2f} is west of target {target_lon:.2f}"
            )
            return False

        moving_west = True
        if closest_idx >= 1:
            prev_lon, prev_lat = coords[closest_idx - 1]
            moving_west = (closest_lon - prev_lon) < 0

        if not moving_west:
            print(
                "    NO: Landward heading: closest point moving eastward at "
                f"({closest_lat:.2f}, {closest_lon:.2f})"
            )
            return False

        print(
            "    OK: Ocean approach: closest point at "
            f"{closest_lon:.2f} is east of target {target_lon:.2f}"
        )
        return True

    return True


def select_analog_simple(
    all_analogs: list[dict[str, Any]],
    target_lat: float,
    target_lon: float,
    max_distance_km: float = 500,
    min_track_points: int | None = None,
    rng: np.random.Generator | None = None,
    land_geom=None,
    allow_land_target: bool = True,
    min_pre_points: int = 6,
    min_post_points: int = 6,
    landfall_datetime: datetime | None = None,
    genesis_min_offshore_km: float = 0.0,
    genesis_month_window: int | None = None,
    use_genesis_kde_weight: bool = False,
    genesis_kde_sigma_km: float = 300.0,
) -> dict[str, Any]:
    """Select a random analog using a simple ocean-side filter."""
    print(f"\nSelecting analog for ({target_lat:.3f}, {target_lon:.3f})")
    print(f"Total analogs: {len(all_analogs)}")

    target_on_land = False
    if land_geom is not None and allow_land_target:
        target_on_land = land_geom.contains(Point(target_lon, target_lat))
        if target_on_land:
            print("Target point is on land: skipping ocean-approach filter")

    land_geom_raw = _extract_land_geom(land_geom)
    landfall_month = landfall_datetime.month if landfall_datetime else None
    genesis_lats = []
    genesis_lons = []
    if use_genesis_kde_weight:
        for analog in all_analogs:
            coords = analog.get("coords") or analog.get("coordinates") or []
            if coords:
                genesis_lons.append(coords[0][0])
                genesis_lats.append(coords[0][1])
    genesis_lats_np = np.array(genesis_lats, dtype=float)
    genesis_lons_np = np.array(genesis_lons, dtype=float)

    nearby: list[tuple[float, dict[str, Any]]] = []
    for analog in all_analogs:
        coords = analog.get("coords") or analog.get("coordinates") or []
        if not coords:
            continue
        if min_track_points is not None and len(coords) < min_track_points:
            continue

        genesis_lon, genesis_lat = coords[0]
        if land_geom_raw is not None and genesis_min_offshore_km > 0:
            genesis_point = Point(genesis_lon, genesis_lat)
            if land_geom_raw.contains(genesis_point):
                continue
            offshore_km = float(land_geom_raw.distance(genesis_point)) * 111.0
            if offshore_km < genesis_min_offshore_km:
                continue

        if landfall_month is not None and genesis_month_window is not None:
            genesis_month = _genesis_month(analog)
            if genesis_month is not None:
                if _month_distance(genesis_month, landfall_month) > genesis_month_window:
                    continue

        distances = [haversine_km(lat, lon, target_lat, target_lon) for lon, lat in coords]
        min_dist_km = min(distances)
        if min_dist_km < max_distance_km:
            nearby.append((min_dist_km, analog))

    print(f"Within {max_distance_km}km: {len(nearby)}")
    if not nearby:
        raise ValueError(f"No analogs within {max_distance_km}km of target")

    valid: list[dict[str, Any]] = []
    weights: list[float] = []
    for _, analog in nearby:
        coords = analog.get("coords") or analog.get("coordinates") or []
        if target_on_land or is_atlantic_approach(coords, target_lat, target_lon):
            closest_idx = _closest_point_index(coords, (target_lat, target_lon))
            if closest_idx < min_pre_points:
                continue
            if (len(coords) - 1 - closest_idx) < min_post_points:
                continue
            analog["_closest_idx"] = closest_idx
            if closest_idx >= 1:
                lon1, lat1 = coords[closest_idx - 1]
                lon2, lat2 = coords[closest_idx]
                analog["_approach_bearing"] = bearing_deg(lat1, lon1, lat2, lon2)
            valid.append(analog)
            if use_genesis_kde_weight:
                weights.append(
                    _kde_weight(
                        coords[0][1],
                        coords[0][0],
                        genesis_lats_np,
                        genesis_lons_np,
                        genesis_kde_sigma_km,
                    )
                )

    print(f"Valid ocean approaches: {len(valid)}")
    if not valid:
        raise ValueError(
            "No valid analogs found. All nearby storms approach from land/west side. "
            "This target may not have historical analogs in IBTrACS."
        )

    rng = rng or np.random.default_rng()
    if use_genesis_kde_weight and weights:
        weights_np = np.array(weights, dtype=float)
        weight_sum = float(np.sum(weights_np))
        if weight_sum > 0:
            probabilities = weights_np / weight_sum
            selected = valid[int(rng.choice(len(valid), p=probabilities))]
        else:
            selected = valid[int(rng.integers(0, len(valid)))]
    else:
        selected = valid[int(rng.integers(0, len(valid)))]
    print(f"OK: Selected: {selected.get('storm_id', 'unknown')}\n")
    return selected
