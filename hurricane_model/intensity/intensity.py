"""Intensity generation."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from hurricane_model.intensity.constraints import apply_max_ri
from hurricane_model.intensity.wind_pressure import pmin_from_vmax


def _cat_midpoint_kt(category: int, config: dict[str, Any]) -> float:
    cat_map = config["intensity"]["cat_midpoints_kt"]
    return float(cat_map[str(category)])


def generate_intensity(
    track: pd.DataFrame,
    landfall_index: int,
    target_category: int,
    config: dict[str, Any],
    rng: np.random.Generator,
) -> tuple[np.ndarray, np.ndarray]:
    """Generate vmax and pmin arrays with simple constraints."""
    n = len(track)
    target_vmax = _cat_midpoint_kt(target_category, config)

    if "vmax" in track.columns:
        prior_series = pd.to_numeric(track["vmax"], errors="coerce")
        if np.isfinite(prior_series.to_numpy(dtype=float)).any():
            prior = prior_series.to_numpy(dtype=float)
        else:
            prior = None
    else:
        prior = None

    if prior is None:
        t = np.linspace(0, 1, n)
        prior = 20 + 80 * np.sin(np.pi * t) ** 1.2

    landfall_value = float(prior[landfall_index])
    if not np.isfinite(landfall_value):
        finite = prior[np.isfinite(prior)]
        landfall_value = float(np.mean(finite)) if finite.size else 1.0

    scale = target_vmax / max(landfall_value, 1.0)
    vmax = prior * scale

    vmax = apply_max_ri(
        vmax,
        max_kt_per_6h=config["intensity"]["max_ri_kt_per_6h"],
        timestep_hours=config["track"]["timestep_hours"],
    )

    decay_rate = config["intensity"]["decay_rate_per_hour"]
    for i in range(landfall_index + 1, n):
        dt_hours = config["track"]["timestep_hours"]
        vmax[i] = vmax[i - 1] * np.exp(-decay_rate * dt_hours)

    vmax = np.maximum(vmax, 10.0)
    pmin = pmin_from_vmax(vmax)
    return vmax, pmin
