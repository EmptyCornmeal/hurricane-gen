"""Wind-pressure relationship (configurable placeholder)."""

from __future__ import annotations

import numpy as np


def pmin_from_vmax(vmax_kt: np.ndarray, slope: float = 0.8, p_env: float = 1010.0) -> np.ndarray:
    """Simple linear relationship for v1."""
    pmin = p_env - slope * vmax_kt
    return np.maximum(pmin, 850.0)
