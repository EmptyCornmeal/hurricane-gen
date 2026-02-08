import json
from pathlib import Path

import pandas as pd


def write_test_cache(tmp_path: Path) -> Path:
    data_raw = tmp_path / "raw"
    data_processed = tmp_path / "processed"
    data_raw.mkdir(parents=True, exist_ok=True)
    data_processed.mkdir(parents=True, exist_ok=True)

    boundaries = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [
                      [
                        [-74.2, 40.5],
                        [-73.8, 40.5],
                        [-73.8, 40.9],
                        [-74.2, 40.9],
                        [-74.2, 40.5],
                      ]
                    ],
                },
            }
        ],
    }
    (data_raw / "world_countries.geojson").write_text(json.dumps(boundaries))

    track = {
        "storm_id": "test_storm",
        "basin": "NA",
        "coords": [
            [-75.0, 39.0],
            [-74.5, 40.0],
            [-74.0, 40.7],
            [-73.5, 41.0],
        ],
        "iso_time": [
            "2025-09-15T06:00:00+00:00",
            "2025-09-15T09:00:00+00:00",
            "2025-09-15T12:00:00+00:00",
            "2025-09-15T15:00:00+00:00",
        ],
        "vmax": [40, 50, 60, 50],
        "pmin": [1005, 1000, 995, 1000],
    }

    df = pd.DataFrame(
        [
            {
                "storm_id": track["storm_id"],
                "basin": track["basin"],
                "coords_json": json.dumps(track["coords"]),
                "iso_time_json": json.dumps(track["iso_time"]),
                "vmax_json": json.dumps(track["vmax"]),
                "pmin_json": json.dumps(track["pmin"]),
            }
        ]
    )
    df.to_parquet(data_processed / "ibtracs_tracks.parquet", index=False)

    dummy_geojson = {"type": "FeatureCollection", "features": []}
    (data_raw / "ibtracs_all_lines.geojson").write_text(json.dumps(dummy_geojson))

    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
project:
  model_version: "0.1.0"
  seed: 42
paths:
  data_raw: "{raw}"
  data_processed: "{processed}"
  outputs: "{outputs}"
ibtracs:
  url: "unused"
  basin_filter: "NA"
  near_radius_km: 600
  cache_geojson: "ibtracs_all_lines.geojson"
  cache_parquet: "ibtracs_tracks.parquet"
boundaries:
  url: "unused"
  cache_geojson: "world_countries.geojson"
coastline:
  cache_geojson: "coastline.geojson"
track:
  timestep_hours: 3
  rotation_max_deg: 0
  max_heading_change_deg: 60
intensity:
  max_ri_kt_per_6h: 30
  decay_rate_per_hour: 0.05
  wind_10min_to_1min_factor: 1.14
  cat_midpoints_kt:
    "1": 85
    "2": 103
    "3": 120
    "4": 143
    "5": 165
qa:
  max_forward_speed_kt: 80
  min_forward_speed_kt: 0
  max_curvature_change_deg: 120
  max_ri_kt_per_6h: 40
outputs:
  write_parquet: false
  write_csv: false
  write_geojson: false
  max_returned: 1
""".format(
            raw=str(data_raw),
            processed=str(data_processed),
            outputs=str(tmp_path / "outputs"),
        )
    )
    return config_path
