"""Scenario generation pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import time

import numpy as np
import pandas as pd

from hurricane_model.config import load_config
from shapely.geometry import Point

from hurricane_model.io.boundaries import load_land_geometry
from hurricane_model.io.exporters import export_geojson
from hurricane_model.io.ibtracs_arcgis import load_ibtracs_tracks
from hurricane_model.intensity.intensity import generate_intensity
from hurricane_model.qa.checks import run_qa_checks
from hurricane_model.qa.plots import plot_intensity_timeseries, plot_track_map
from hurricane_model.track.analog import select_analog_simple
from hurricane_model.track.kinematics import compute_heading_speed
from hurricane_model.track.landfall import detect_landfall
from hurricane_model.track.perturb import perturb_track
from hurricane_model.utils import haversine_km
from hurricane_model.progress import Stage, emit_progress, emit_timing


@dataclass
class ScenarioResult:
    scenario_id: str
    track_df: pd.DataFrame
    metadata: dict[str, Any]
    geojson: dict[str, Any]
    qa_flags: dict[str, Any]


def _parse_datetime(dt_str: str | None) -> datetime | None:
    if not dt_str:
        return None
    return datetime.fromisoformat(dt_str.replace("Z", "+00:00"))


def _apply_time_warp(
    track: pd.DataFrame,
    landfall_index: int,
    landfall_datetime: datetime | None,
    timestep_hours: float,
) -> pd.DataFrame:
    """Assign or shift timestamps so landfall aligns with requested datetime."""
    if landfall_datetime is None:
        base = datetime(2000, 1, 1, tzinfo=timezone.utc)
    else:
        base = landfall_datetime.astimezone(timezone.utc)

    times = []
    for idx in range(len(track)):
        delta = timedelta(hours=(idx - landfall_index) * timestep_hours)
        times.append((base + delta).isoformat())

    track["time_utc"] = times
    return track


def _wind_to_category(vmax_kt: np.ndarray) -> tuple[np.ndarray, list[str]]:
    categories = np.zeros(len(vmax_kt), dtype=int)
    labels = np.full(len(vmax_kt), "Tropical Depression", dtype=object)

    ts_mask = (vmax_kt >= 34) & (vmax_kt < 64)
    labels[ts_mask] = "Tropical Storm"

    cat1 = (vmax_kt >= 64) & (vmax_kt < 83)
    cat2 = (vmax_kt >= 83) & (vmax_kt < 96)
    cat3 = (vmax_kt >= 96) & (vmax_kt < 113)
    cat4 = (vmax_kt >= 113) & (vmax_kt < 137)
    cat5 = vmax_kt >= 137

    categories[cat1] = 1
    categories[cat2] = 2
    categories[cat3] = 3
    categories[cat4] = 4
    categories[cat5] = 5

    labels[cat1] = "Category 1"
    labels[cat2] = "Category 2"
    labels[cat3] = "Category 3"
    labels[cat4] = "Category 4"
    labels[cat5] = "Category 5"

    return categories, labels.tolist()


def add_environmental_attributes(track: pd.DataFrame, land_geometry) -> pd.DataFrame:
    """Add environmental context columns to the track DataFrame."""
    over_land = []
    for _, row in track.iterrows():
        point = Point(row["lon"], row["lat"])
        over_land.append(bool(land_geometry.contains(point)))

    track["over_land_flag"] = over_land
    track["sst_c"] = np.nan
    track["shear_ms"] = np.nan
    track["rh_mid_pct"] = np.nan
    track["distance_to_land_km"] = np.nan
    return track


def _unique_scenario_id(base_id: str, outputs_dir: Path | None) -> str:
    if outputs_dir is None:
        return base_id

    scenario_id = base_id
    counter = 1
    while (outputs_dir / scenario_id).exists():
        scenario_id = f"{base_id}_{counter:02d}"
        counter += 1
    return scenario_id


def generate_scenarios(
    landfall_lat: float,
    landfall_lon: float,
    category: int,
    landfall_datetime: str | None,
    n_candidates: int,
    seed: int | None = None,
    config_path: str | None = None,
    n_output: int | None = None,
    outputs_dir: Path | None = None,
) -> list[ScenarioResult]:
    """Generate scenario candidates and return the best results."""
    print("=" * 60)
    print("STAGE: Scenario Generation")
    print("=" * 60)
    emit_progress(Stage.INIT, "Starting scenario generation", percent=0.0)
    config = load_config(config_path)
    rng = np.random.default_rng(seed if seed is not None else config["project"]["seed"])

    project_root = Path(config["project_root"])
    data_raw = project_root / config["paths"]["data_raw"]
    data_processed = project_root / config["paths"]["data_processed"]

    print(f"Generating {n_candidates} scenarios for Cat {category} landfall at ({landfall_lat}, {landfall_lon})")

    print("Loading land geometry...")
    land_start = time.perf_counter()
    emit_progress(Stage.LOAD_LAND, "Loading land geometry", percent=10.0)
    land_geom = load_land_geometry(config, data_raw)
    emit_timing(Stage.LOAD_LAND, time.perf_counter() - land_start)
    print("  OK: Land geometry loaded")

    print("Loading IBTrACS tracks...")
    ibtracs_start = time.perf_counter()
    emit_progress(Stage.LOAD_IBTRACS, "Loading IBTrACS tracks", percent=20.0)
    tracks = load_ibtracs_tracks(config, data_raw, data_processed)
    emit_timing(Stage.LOAD_IBTRACS, time.perf_counter() - ibtracs_start)
    print(f"  OK: Loaded {len(tracks)} historical tracks")

    target_point = (landfall_lat, landfall_lon)
    target_dt = _parse_datetime(landfall_datetime)

    print(f"Filtering analogs within {config['ibtracs']['near_radius_km']} km of target...")
    candidates_start = time.perf_counter()
    emit_progress(Stage.FILTER_ANALOGS, "Generating candidate scenarios", percent=40.0)

    candidates = []
    for idx in range(n_candidates):
        print("\n" + "-" * 60)
        print(f"[Scenario {idx + 1}/{n_candidates}]")
        analog = select_analog_simple(
            all_analogs=tracks,
            target_lat=landfall_lat,
            target_lon=landfall_lon,
            max_distance_km=config["ibtracs"]["near_radius_km"],
            min_track_points=config["track"].get("min_track_points"),
            rng=rng,
            land_geom=land_geom,
            allow_land_target=config["track"].get("allow_land_target", True),
            min_pre_points=config["track"].get("min_pre_landfall_points", 6),
            min_post_points=config["track"].get("min_post_landfall_points", 6),
            landfall_datetime=target_dt,
            genesis_min_offshore_km=config["track"].get("genesis_min_offshore_km", 0.0),
            genesis_month_window=config["track"].get("genesis_month_window"),
            use_genesis_kde_weight=config["track"].get("use_genesis_kde_weight", False),
            genesis_kde_sigma_km=config["track"].get("genesis_kde_sigma_km", 300.0),
        )
        print(f"  Selected analog: {analog['storm_id']}")
        print(f"  Original track vertices: {len(analog.get('coords', []))}")
        if analog.get("_approach_bearing") is not None:
            print(f"  Approach bearing: {analog['_approach_bearing']:.1f} deg")
        if analog.get("_ocean_distance_km") is not None:
            print(f"  Ocean approach distance: {analog['_ocean_distance_km']:.1f} km")
        track = perturb_track(
            analog,
            target_point=target_point,
            rotation_max_deg=config["track"]["rotation_max_deg"],
            rng=rng,
        )
        print(f"  After perturbation: {len(track)} vertices")

        landfall_index_actual, landfall_flags = detect_landfall(track, land_geom)
        closest_idx = int(
            np.argmin(
                [
                    haversine_km(lat, lon, landfall_lat, landfall_lon)
                    for lon, lat in zip(track["lon"], track["lat"])
                ]
            )
        )
        landfall_index = closest_idx
        if 0 <= landfall_index < len(landfall_flags):
            landfall_flags[landfall_index] = True
        track["landfall_flag"] = landfall_flags
        print(
            f"  Landfall index (actual): {landfall_index_actual}, "
            f"target index: {landfall_index}"
        )

        track = _apply_time_warp(
            track,
            landfall_index=landfall_index,
            landfall_datetime=target_dt,
            timestep_hours=config["track"]["timestep_hours"],
        )
        if landfall_index < len(track):
            print(f"  Landfall aligned to: {track.loc[landfall_index, 'time_utc']}")

        vmax_kt, pmin_mb = generate_intensity(
            track,
            landfall_index=landfall_index,
            target_category=category,
            config=config,
            rng=rng,
        )
        track["vmax_kt"] = vmax_kt
        track["pmin_mb"] = pmin_mb
        if landfall_index < len(track):
            print(f"  Target intensity: Cat {category} ({vmax_kt[landfall_index]:.1f} kt)")

        hur_cat, hur_label = _wind_to_category(vmax_kt)
        track["hur_cat"] = hur_cat
        track["hur_label"] = hur_label

        heading_deg, forward_speed_kt = compute_heading_speed(track)
        track["heading_deg"] = heading_deg
        track["forward_speed_kt"] = forward_speed_kt

        track = add_environmental_attributes(track, land_geom)

        for column in [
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
        ]:
            track[column] = np.nan

        qa_flags = run_qa_checks(track, config)
        distance_km = haversine_km(
            track.loc[landfall_index, "lat"],
            track.loc[landfall_index, "lon"],
            landfall_lat,
            landfall_lon,
        )
        print(f"  Closest approach: {distance_km:.1f} km from target")

        track = track.drop(columns=["vmax", "pmin"], errors="ignore")
        if len(track) < 10:
            print("  WARNING: Track has fewer than 10 vertices")

        candidates.append((qa_flags, distance_km, track, analog["storm_id"]))

    emit_timing(Stage.FILTER_ANALOGS, time.perf_counter() - candidates_start)

    candidates.sort(key=lambda item: (not item[0]["pass"], item[1]))
    max_returned = n_output or config["outputs"]["max_returned"]

    results: list[ScenarioResult] = []
    export_start = time.perf_counter()
    emit_progress(Stage.EXPORT_OUTPUTS, "Exporting outputs", percent=80.0)
    qa_start: float | None = None
    outputs_root = outputs_dir or (project_root / config["paths"]["outputs"])
    for qa_flags, _, track_df, analog_id in candidates[:max_returned]:
        scenario_id = _unique_scenario_id(
            f"scn_{rng.integers(1_000_000_000):09d}",
            outputs_dir,
        )
        if seed is None:
            creation_timestamp = datetime.now(timezone.utc).isoformat()
        else:
            fixed_time = target_dt or datetime(2000, 1, 1, tzinfo=timezone.utc)
            creation_timestamp = fixed_time.isoformat()
        metadata = {
            "scenario_id": scenario_id,
            "creation_timestamp": creation_timestamp,
            "target_landfall_point": {"lat": landfall_lat, "lon": landfall_lon},
            "target_category": category,
            "landfall_datetime": landfall_datetime,
            "stress_test_flag": category >= 4,
            "seed": seed,
            "analog_source_ids": [analog_id],
            "model_version": config["project"]["model_version"],
        }
        track_df = track_df.copy()
        track_df["storm_id"] = scenario_id
        geojson = export_geojson(track_df, metadata)
        vertices_count = len(geojson["features"][0]["geometry"]["coordinates"])
        print(f"  VALIDATION: Geometry vertices={vertices_count}, CSV rows={len(track_df)}")
        if vertices_count != len(track_df):
            print("  WARNING: Geometry/CSV mismatch")
        print(f"  Exporting to: {outputs_root}/{scenario_id}")
        if outputs_dir is not None:
            scenario_dir = outputs_dir / scenario_id
            scenario_dir.mkdir(parents=True, exist_ok=True)
            if qa_start is None:
                qa_start = time.perf_counter()
                emit_progress(Stage.QA_PLOTS, "Generating QA plots", percent=90.0)
            plot_track_map(
                track_df,
                land_geom,
                (landfall_lat, landfall_lon),
                scenario_dir / "track_map.png",
            )
            plot_intensity_timeseries(track_df, scenario_dir / "intensity_timeseries.png")

        results.append(
            ScenarioResult(
                scenario_id=scenario_id,
                track_df=track_df,
                metadata=metadata,
                geojson=geojson,
                qa_flags=qa_flags,
            )
        )

    emit_timing(Stage.EXPORT_OUTPUTS, time.perf_counter() - export_start)
    if qa_start is not None:
        emit_timing(Stage.QA_PLOTS, time.perf_counter() - qa_start)
    emit_progress(Stage.COMPLETE, "Scenario generation complete", percent=100.0)

    return results
