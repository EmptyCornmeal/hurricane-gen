"""Size module placeholder for v1."""

from __future__ import annotations

import numpy as np


def placeholder_radii(n: int) -> dict[str, np.ndarray]:
    """Return NaN placeholders for size fields."""
    nan = np.full(n, np.nan)
    return {
        "rmw_km": nan,
        "r34_ne_km": nan,
        "r34_se_km": nan,
        "r34_sw_km": nan,
        "r34_nw_km": nan,
        "r50_ne_km": nan,
        "r50_se_km": nan,
        "r50_sw_km": nan,
        "r50_nw_km": nan,
        "r64_ne_km": nan,
        "r64_se_km": nan,
        "r64_sw_km": nan,
        "r64_nw_km": nan,
    }
