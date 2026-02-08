"""QA checks for generated scenarios."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def run_qa_checks(track: pd.DataFrame, config: dict[str, Any]) -> dict[str, Any]:
    flags = {
        "forward_speed_ok": True,
        "intensification_ok": True,
        "curvature_ok": True,
        "pass": True,
    }

    speed = track["forward_speed_kt"].to_numpy()
    if speed.size:
        if speed.max() > config["qa"]["max_forward_speed_kt"]:
            flags["forward_speed_ok"] = False
        if speed.min() < config["qa"]["min_forward_speed_kt"]:
            flags["forward_speed_ok"] = False

    vmax = track["vmax_kt"].to_numpy()
    max_step = config["qa"]["max_ri_kt_per_6h"] * (config["track"]["timestep_hours"] / 6.0)
    if vmax.size > 1 and np.max(np.diff(vmax)) > max_step:
        flags["intensification_ok"] = False

    heading = track["heading_deg"].to_numpy()
    if heading.size > 2:
        diffs = np.abs(np.diff(heading))
        diffs = np.minimum(diffs, 360 - diffs)
        if np.max(diffs) > config["qa"]["max_curvature_change_deg"]:
            flags["curvature_ok"] = False

    flags["pass"] = all(
        [flags["forward_speed_ok"], flags["intensification_ok"], flags["curvature_ok"]]
    )
    return flags
