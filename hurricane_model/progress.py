"""Structured progress events for CLI and API integration."""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from typing import Any


class Stage(str, Enum):
    INIT = "init"
    LOAD_LAND = "load_land"
    LOAD_IBTRACS = "load_ibtracs"
    FILTER_ANALOGS = "filter_analogs"
    SELECT_ANALOG = "select_analog"
    PERTURB_TRACK = "perturb_track"
    DETECT_LANDFALL = "detect_landfall"
    GENERATE_INTENSITY = "generate_intensity"
    EXPORT_OUTPUTS = "export_outputs"
    QA_PLOTS = "qa_plots"
    COMPLETE = "complete"


@dataclass(frozen=True)
class ProgressEvent:
    stage: Stage
    message: str
    percent: float | None = None

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "type": "progress",
            "stage": self.stage.value,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "message": self.message,
        }
        if self.percent is not None:
            payload["percent"] = self.percent
        return payload


def _emit(prefix: str, payload: dict[str, Any]) -> None:
    line = f"{prefix}:{json.dumps(payload, ensure_ascii=True)}"
    print(line, file=sys.stderr, flush=True)


def emit_progress(stage: Stage, message: str, percent: float | None = None) -> None:
    event = ProgressEvent(stage=stage, message=message, percent=percent)
    _emit("PROGRESS", event.to_dict())


def emit_timing(stage: Stage, elapsed_seconds: float) -> None:
    payload = {
        "type": "timing",
        "stage": stage.value,
        "elapsed": elapsed_seconds,
    }
    _emit("TIMING", payload)


def emit_error(stage: Stage, error: str) -> None:
    payload = {
        "type": "error",
        "stage": stage.value,
        "error": error,
    }
    _emit("ERROR", payload)
