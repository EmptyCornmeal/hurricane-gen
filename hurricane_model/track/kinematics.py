"""Track kinematics."""

from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

from hurricane_model.utils import bearing_deg, haversine_km


def _parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def compute_heading_speed(track: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    n = len(track)
    heading = np.zeros(n)
    speed = np.zeros(n)

    for i in range(1, n):
        lat1, lon1 = track.loc[i - 1, "lat"], track.loc[i - 1, "lon"]
        lat2, lon2 = track.loc[i, "lat"], track.loc[i, "lon"]
        heading[i] = bearing_deg(lat1, lon1, lat2, lon2)

        dist_km = haversine_km(lat1, lon1, lat2, lon2)
        t1 = _parse_time(track.loc[i - 1, "time_utc"])
        t2 = _parse_time(track.loc[i, "time_utc"])
        if t1 and t2:
            hours = max((t2 - t1).total_seconds() / 3600.0, 0.001)
        else:
            hours = 3.0
        speed[i] = dist_km / hours * 0.539957

    heading[0] = heading[1] if n > 1 else 0.0
    speed[0] = speed[1] if n > 1 else 0.0
    return heading, speed
