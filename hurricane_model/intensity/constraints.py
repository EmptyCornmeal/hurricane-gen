"""Intensity constraints."""

from __future__ import annotations

import numpy as np


def apply_max_ri(vmax: np.ndarray, max_kt_per_6h: float, timestep_hours: float) -> np.ndarray:
    """Limit intensification rate per time step."""
    vmax_limited = vmax.copy()
    max_step = max_kt_per_6h * (timestep_hours / 6.0)

    for i in range(1, len(vmax_limited)):
        delta = vmax_limited[i] - vmax_limited[i - 1]
        if delta > max_step:
            vmax_limited[i] = vmax_limited[i - 1] + max_step
        elif delta < -max_step:
            vmax_limited[i] = vmax_limited[i - 1] - max_step

    return vmax_limited
