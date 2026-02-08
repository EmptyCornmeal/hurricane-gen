"""Output exporters for tracks, metadata, and geometry."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd


REQUIRED_COLUMNS = [
    "storm_id",
    "time_utc",
    "lat",
    "lon",
    "vmax_kt",
    "pmin_mb",
    "rmw_km",
    "r34_ne_km",
    "r34_se_km",
    "r34_sw_km",
    "r34_nw_km",
    "r50_ne_km",
    "r50_se_km",
    "r50_sw_km",
    "r50_nw_km",
    "r64_ne_km",
    "r64_se_km",
    "r64_sw_km",
    "r64_nw_km",
    "heading_deg",
    "forward_speed_kt",
    "landfall_flag",
    "over_land_flag",
    "sst_c",
    "shear_ms",
    "rh_mid_pct",
    "distance_to_land_km",
]


def export_track(track_df: pd.DataFrame, scenario_dir: Path, config: dict[str, Any]) -> None:
    scenario_dir.mkdir(parents=True, exist_ok=True)

    missing = [col for col in REQUIRED_COLUMNS if col not in track_df.columns]
    if missing:
        raise ValueError(f"Track output missing required columns: {missing}")

    if config["outputs"].get("write_csv", True):
        track_df.to_csv(scenario_dir / "track.csv", index=False)
    if config["outputs"].get("write_parquet", True):
        track_df.to_parquet(scenario_dir / "track.parquet", index=False)


def _sanitize_for_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _sanitize_for_json(val) for key, val in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize_for_json(item) for item in value]
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def export_metadata(metadata: dict[str, Any], scenario_dir: Path) -> None:
    scenario_dir.mkdir(parents=True, exist_ok=True)
    (scenario_dir / "scenario_metadata.json").write_text(
        json.dumps(_sanitize_for_json(metadata), indent=2),
        encoding="utf-8",
    )


def export_geojson(track_df: pd.DataFrame, metadata: dict[str, Any]) -> dict[str, Any]:
    coordinates = [[lon, lat] for lon, lat in zip(track_df["lon"], track_df["lat"])]
    return {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": coordinates,
                },
                "properties": _sanitize_for_json(metadata),
            }
        ],
    }


def export_geojson_file(geojson: dict[str, Any], scenario_dir: Path) -> None:
    scenario_dir.mkdir(parents=True, exist_ok=True)
    (scenario_dir / "track.geojson").write_text(
        json.dumps(_sanitize_for_json(geojson), indent=2),
        encoding="utf-8",
    )


def export_track_points_geojson(track_df: pd.DataFrame, scenario_dir: Path) -> None:
    scenario_dir.mkdir(parents=True, exist_ok=True)
    features = []
    for idx, row in track_df.reset_index(drop=True).iterrows():
        hur_cat = int(row["hur_cat"]) if "hur_cat" in row and pd.notna(row["hur_cat"]) else None
        hur_label = row["hur_label"] if "hur_label" in row else None
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "Point",
                    "coordinates": [row["lon"], row["lat"]],
                },
                "properties": {
                    "storm_id": row["storm_id"],
                    "time_utc": row["time_utc"],
                    "vmax_kt": row["vmax_kt"],
                    "pmin_mb": row["pmin_mb"],
                    "heading_deg": row["heading_deg"],
                    "forward_speed_kt": row["forward_speed_kt"],
                    "landfall_flag": row["landfall_flag"],
                    "timestep_index": int(idx),
                    "hur_cat": hur_cat,
                    "hur_label": hur_label,
                },
            }
        )

    geojson = {"type": "FeatureCollection", "features": features}
    (scenario_dir / "track_points.geojson").write_text(
        json.dumps(_sanitize_for_json(geojson), indent=2),
        encoding="utf-8",
    )


def export_track_segments_geojson(track_df: pd.DataFrame, scenario_dir: Path) -> None:
    scenario_dir.mkdir(parents=True, exist_ok=True)
    features = []
    rows = track_df.reset_index(drop=True)
    for idx in range(len(rows) - 1):
        start = rows.loc[idx]
        end = rows.loc[idx + 1]
        hur_cat = int(start["hur_cat"]) if "hur_cat" in start and pd.notna(start["hur_cat"]) else None
        hur_label = start["hur_label"] if "hur_label" in start else None
        features.append(
            {
                "type": "Feature",
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [start["lon"], start["lat"]],
                        [end["lon"], end["lat"]],
                    ],
                },
                "properties": {
                    "storm_id": start["storm_id"],
                    "segment_index": int(idx),
                    "time_start": start["time_utc"],
                    "time_end": end["time_utc"],
                    "vmax_kt": start["vmax_kt"],
                    "pmin_mb": start["pmin_mb"],
                    "heading_deg": start["heading_deg"],
                    "forward_speed_kt": start["forward_speed_kt"],
                    "hur_cat": hur_cat,
                    "hur_label": hur_label,
                },
            }
        )

    geojson = {"type": "FeatureCollection", "features": features}
    (scenario_dir / "track_segments.geojson").write_text(
        json.dumps(_sanitize_for_json(geojson), indent=2),
        encoding="utf-8",
    )
