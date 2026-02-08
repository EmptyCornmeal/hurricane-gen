"""IBTrACS ArcGIS FeatureServer ingestion and caching."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
from hurricane_model.io.download import download_ibtracs_lines


def fetch_ibtracs_geojson(config: dict[str, Any], data_raw: Path) -> dict[str, Any]:
    cache_path = data_raw / config["ibtracs"]["cache_geojson"]
    if not cache_path.exists():
        cache_path = download_ibtracs_lines(config, data_raw)
    return json.loads(cache_path.read_text(encoding="utf-8"))


def _parse_list_value(value: Any) -> list[Any] | None:
    if value is None:
        return None
    if isinstance(value, list):
        return value
    if isinstance(value, str) and "," in value:
        return [item.strip() for item in value.split(",")]
    return None


def _find_points_shp(data_raw: Path, points_dir: str | None, points_shp: str | None) -> Path | None:
    if points_dir:
        candidate = data_raw / points_dir
    else:
        candidate = data_raw

    if points_shp:
        shp_path = candidate / points_shp
        return shp_path if shp_path.exists() else None

    matches = list(candidate.rglob("*.shp"))
    for match in matches:
        if "points" in match.name.lower():
            return match
    return matches[0] if matches else None


def _build_tracks_from_points(gdf: gpd.GeoDataFrame, basin_filter: str | None) -> list[dict[str, Any]]:
    if "SID" not in gdf.columns or "ISO_TIME" not in gdf.columns:
        raise RuntimeError("IBTrACS points file missing required columns: SID, ISO_TIME")

    if basin_filter and "BASIN" in gdf.columns:
        gdf = gdf[gdf["BASIN"] == basin_filter]

    gdf = gdf[gdf.geometry.type == "Point"].copy()
    gdf["ISO_TIME"] = pd.to_datetime(gdf["ISO_TIME"], errors="coerce", utc=True)
    gdf = gdf.dropna(subset=["ISO_TIME"])
    gdf = gdf.sort_values(["SID", "ISO_TIME"])

    tracks: list[dict[str, Any]] = []
    for storm_id, group in gdf.groupby("SID"):
        coords = [[row.geometry.x, row.geometry.y] for _, row in group.iterrows()]
        iso_time = [row.isoformat() for row in group["ISO_TIME"]]
        if "USA_WIND" in group.columns:
            vmax = group["USA_WIND"].tolist()
        elif "WIND" in group.columns:
            vmax = group["WIND"].tolist()
        else:
            vmax = [None] * len(group)

        if "USA_PRES" in group.columns:
            pmin = group["USA_PRES"].tolist()
        elif "PRES" in group.columns:
            pmin = group["PRES"].tolist()
        else:
            pmin = [None] * len(group)
        basin = group["BASIN"].iloc[0] if "BASIN" in group.columns else None

        tracks.append(
            {
                "storm_id": storm_id,
                "basin": basin,
                "coords": coords,
                "iso_time": iso_time,
                "vmax": vmax,
                "pmin": pmin,
            }
        )

    return tracks


def _extract_track(feature: dict[str, Any], fallback_id: str) -> dict[str, Any] | None:
    geometry = feature.get("geometry") or {}
    coords = geometry.get("coordinates")
    if not coords:
        return None

    geom_type = geometry.get("type")
    if geom_type == "MultiLineString":
        coords = [point for segment in coords for point in segment]
    elif geom_type != "LineString":
        return None

    coords = [[point[0], point[1]] for point in coords if len(point) >= 2]

    props = feature.get("properties") or {}
    storm_id = props.get("SID") or props.get("STORM_ID") or props.get("storm_id") or fallback_id
    basin = props.get("BASIN") or props.get("basin")

    iso_time = _parse_list_value(props.get("ISO_TIME"))
    vmax = _parse_list_value(props.get("USA_WIND")) or _parse_list_value(props.get("WIND"))
    pmin = _parse_list_value(props.get("USA_PRES")) or _parse_list_value(props.get("PRES"))

    return {
        "storm_id": storm_id,
        "basin": basin,
        "coords": coords,
        "iso_time": iso_time,
        "vmax": vmax,
        "pmin": pmin,
        "properties": props,
    }


def _serialize_tracks(tracks: list[dict[str, Any]]) -> pd.DataFrame:
    rows = []
    for track in tracks:
        rows.append(
            {
                "storm_id": track["storm_id"],
                "basin": track.get("basin"),
                "coords_json": json.dumps(track["coords"]),
                "iso_time_json": json.dumps(track.get("iso_time")),
                "vmax_json": json.dumps(track.get("vmax")),
                "pmin_json": json.dumps(track.get("pmin")),
            }
        )
    return pd.DataFrame(rows)


def _deserialize_tracks(df: pd.DataFrame) -> list[dict[str, Any]]:
    tracks = []
    for _, row in df.iterrows():
        tracks.append(
            {
                "storm_id": row["storm_id"],
                "basin": row.get("basin"),
                "coords": json.loads(row["coords_json"]),
                "iso_time": json.loads(row["iso_time_json"]) if row.get("iso_time_json") else None,
                "vmax": json.loads(row["vmax_json"]) if row.get("vmax_json") else None,
                "pmin": json.loads(row["pmin_json"]) if row.get("pmin_json") else None,
            }
        )
    return tracks


def load_ibtracs_tracks(
    config: dict[str, Any],
    data_raw: Path,
    data_processed: Path,
) -> list[dict[str, Any]]:
    data_processed.mkdir(parents=True, exist_ok=True)
    parquet_path = data_processed / config["ibtracs"]["cache_parquet"]
    if parquet_path.exists():
        df = pd.read_parquet(parquet_path)
        return _deserialize_tracks(df)

    points_shp = _find_points_shp(
        data_raw,
        config["ibtracs"].get("points_dir"),
        config["ibtracs"].get("points_shp"),
    )
    if config["ibtracs"].get("use_points") and points_shp:
        gdf = gpd.read_file(points_shp)
        tracks = _build_tracks_from_points(gdf, basin_filter=config["ibtracs"].get("basin_filter"))
        df = _serialize_tracks(tracks)
        df.to_parquet(parquet_path, index=False)
        return tracks

    geojson = fetch_ibtracs_geojson(config, data_raw)
    tracks: list[dict[str, Any]] = []
    for idx, feature in enumerate(geojson.get("features", [])):
        track = _extract_track(feature, fallback_id=f"storm_{idx:06d}")
        if track:
            tracks.append(track)

    df = _serialize_tracks(tracks)
    df.to_parquet(parquet_path, index=False)
    return tracks
