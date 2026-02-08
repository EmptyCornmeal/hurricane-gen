"""Command-line interface."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from datetime import datetime, timezone

from hurricane_model.config import load_config
from hurricane_model.io.download import ensure_data_local
from hurricane_model.io.exporters import (
    export_geojson_file,
    export_metadata,
    export_track,
    export_track_points_geojson,
    export_track_segments_geojson,
)
from hurricane_model.io.registry import ScenarioRegistry
from hurricane_model.scenario import generate_scenarios
from hurricane_model.track.swath import create_geometric_swath, export_swath_geojson


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Hurricane scenario generator")
    subparsers = parser.add_subparsers(dest="command", required=True)

    generate = subparsers.add_parser("generate", help="Generate scenario hurricanes")
    generate.add_argument("--landfall-lat", type=float, required=True)
    generate.add_argument("--landfall-lon", type=float, required=True)
    generate.add_argument("--category", type=int, choices=[1, 2, 3, 4, 5], required=True)
    generate.add_argument("--landfall-datetime", type=str, default=None)
    generate.add_argument("--n-candidates", type=int, default=200)
    generate.add_argument("--n-output", type=int, default=None)
    generate.add_argument("--run-id", type=str, default=None)
    generate.add_argument("--seed", type=int, default=None)
    generate.add_argument("--config", type=str, default=None)
    generate.add_argument("--csv", action=argparse.BooleanOptionalAction, default=None)
    generate.add_argument("--parquet", action=argparse.BooleanOptionalAction, default=None)
    generate.add_argument("--geojson-line", action=argparse.BooleanOptionalAction, default=None)
    generate.add_argument("--geojson-points", action=argparse.BooleanOptionalAction, default=None)
    generate.add_argument("--geojson-segments", action=argparse.BooleanOptionalAction, default=None)

    fetch = subparsers.add_parser("fetch-data", help="Download and cache required datasets")
    fetch.add_argument("--config", type=str, default=None)

    list_scenarios = subparsers.add_parser("list-scenarios", help="List recent scenarios")
    list_scenarios.add_argument("--limit", type=int, default=20)

    describe = subparsers.add_parser("describe", help="Describe a scenario by ID")
    describe.add_argument("scenario_id", type=str)

    return parser


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()

    config = load_config(args.config)
    project_root = Path(config["project_root"])
    outputs_dir = project_root / config["paths"]["outputs"]
    data_raw = project_root / config["paths"]["data_raw"]

    if args.command == "fetch-data":
        paths = ensure_data_local(config, data_raw)
        boundaries_count = json.loads(paths["boundaries"].read_text(encoding="utf-8")).get("features", [])
        ibtracs_count = json.loads(paths["ibtracs"].read_text(encoding="utf-8")).get("features", [])
        print(f"Boundaries: {paths['boundaries']} ({len(boundaries_count)} features)")
        print(f"IBTrACS: {paths['ibtracs']} ({len(ibtracs_count)} features)")
        return

    if args.command == "list-scenarios":
        registry = ScenarioRegistry(project_root / "data" / "scenarios.db")
        scenarios = registry.list_scenarios(args.limit)
        print(scenarios.to_string(index=False))
        return

    if args.command == "describe":
        registry = ScenarioRegistry(project_root / "data" / "scenarios.db")
        scenario = registry.get_scenario(args.scenario_id)
        if scenario is None:
            print(f"Scenario {args.scenario_id} not found")
        else:
            print(json.dumps(scenario, indent=2, default=str))
        return

    if args.command == "generate":
        outputs_cfg = config.get("outputs", {})
        n_output_effective = args.n_output if args.n_output is not None else args.n_candidates
        outputs_cfg["max_returned"] = n_output_effective
        if args.csv is not None:
            outputs_cfg["write_csv"] = args.csv
        if args.parquet is not None:
            outputs_cfg["write_parquet"] = args.parquet
        if args.geojson_line is not None:
            outputs_cfg["geojson_line"] = args.geojson_line
        if args.geojson_points is not None:
            outputs_cfg["geojson_points"] = args.geojson_points
        if args.geojson_segments is not None:
            outputs_cfg["geojson_segments"] = args.geojson_segments
        config["outputs"] = outputs_cfg

        outputs_dir.mkdir(parents=True, exist_ok=True)
        if args.run_id:
            run_id = args.run_id
        else:
            run_id = datetime.now(timezone.utc).strftime("run_%Y%m%d_%H%M%S")
        run_dir = outputs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        results = generate_scenarios(
            landfall_lat=args.landfall_lat,
            landfall_lon=args.landfall_lon,
            category=args.category,
            landfall_datetime=args.landfall_datetime,
            n_candidates=args.n_candidates,
            seed=args.seed,
            config_path=args.config,
            n_output=n_output_effective,
            outputs_dir=run_dir,
        )

        for result in results:
            scenario_dir = run_dir / result.scenario_id
            scenario_dir.mkdir(parents=True, exist_ok=True)
            export_track(result.track_df, scenario_dir, config)

            outputs_cfg = config.get("outputs", {})
            geojson_line = outputs_cfg.get("geojson_line", outputs_cfg.get("write_geojson", True))
            geojson_points = outputs_cfg.get("geojson_points", False)
            geojson_segments = outputs_cfg.get("geojson_segments", False)

            if geojson_line:
                export_geojson_file(result.geojson, scenario_dir)
                print(f"    OK: track.geojson (LineString, {len(result.track_df)} vertices)")
            if geojson_points:
                export_track_points_geojson(result.track_df, scenario_dir)
                print(f"    OK: track_points.geojson (Points, {len(result.track_df)} features)")
            if geojson_segments:
                export_track_segments_geojson(result.track_df, scenario_dir)
                print(f"    OK: track_segments.geojson (Segments, {len(result.track_df) - 1} features)")

            swath_cfg = config.get("swath", {})
            if swath_cfg.get("export_swath", True):
                track_coords = list(zip(result.track_df["lon"], result.track_df["lat"]))
                swath_polygon = create_geometric_swath(
                    track_coords,
                    buffer_km=swath_cfg.get("geometric_buffer_km", 75),
                )
                export_swath_geojson(swath_polygon, result.metadata, scenario_dir / "track_swath.geojson")
                if swath_polygon is not None:
                    print("    OK: track_swath.geojson (geometric buffer)")

            export_metadata(result.metadata, scenario_dir)
            registry = ScenarioRegistry(project_root / "data" / "scenarios.db")
            registry.register(result.metadata)

        manifest = {
            "run_id": run_id,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "scenario_ids": [result.scenario_id for result in results],
            "inputs": {
                "landfall_lat": args.landfall_lat,
                "landfall_lon": args.landfall_lon,
                "category": args.category,
                "landfall_datetime": args.landfall_datetime,
                "n_candidates": args.n_candidates,
                "n_output": n_output_effective,
                "seed": args.seed,
            },
        }
        (run_dir / "run_manifest.json").write_text(
            json.dumps(manifest, indent=2),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
