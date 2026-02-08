"""Shared utility functions."""

from __future__ import annotations

from math import atan2, cos, degrees, radians, sin, sqrt

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometers."""
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = sin(dlat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return EARTH_RADIUS_KM * c


def bearing_deg(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial bearing in degrees from point 1 to point 2."""
    lat1_r = radians(lat1)
    lat2_r = radians(lat2)
    dlon = radians(lon2 - lon1)
    x = sin(dlon) * cos(lat2_r)
    y = cos(lat1_r) * sin(lat2_r) - sin(lat1_r) * cos(lat2_r) * cos(dlon)
    brng = (degrees(atan2(x, y)) + 360) % 360
    return brng


def equirectangular_xy_km(lat: float, lon: float, lat0: float, lon0: float) -> tuple[float, float]:
    """Approximate conversion to local Cartesian coordinates in kilometers."""
    x = radians(lon - lon0) * cos(radians(lat0)) * EARTH_RADIUS_KM
    y = radians(lat - lat0) * EARTH_RADIUS_KM
    return x, y


def xy_km_to_latlon(x: float, y: float, lat0: float, lon0: float) -> tuple[float, float]:
    """Approximate conversion from local Cartesian kilometers to lat/lon."""
    lat = lat0 + degrees(y / EARTH_RADIUS_KM)
    lon = lon0 + degrees(x / (EARTH_RADIUS_KM * cos(radians(lat0))))
    return lat, lon
