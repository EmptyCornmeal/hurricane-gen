"""Boundary and landmask caching."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from hurricane_model.io.download import download_world_countries_geojson
from shapely.geometry import shape
from shapely.ops import unary_union
from shapely.prepared import prep
from shapely import wkb

_LAND_CACHE: dict[str, Any] = {}

NA_ISO_CODES = {
    "US",
    "CA",
    "MX",
    "BM",
    "BS",
    "BB",
    "CU",
    "DO",
    "HT",
    "JM",
    "PR",
    "TT",
    "AG",
    "AI",
    "AW",
    "BQ",
    "VG",
    "KY",
    "CW",
    "DM",
    "GD",
    "GP",
    "MQ",
    "MS",
    "KN",
    "LC",
    "MF",
    "VC",
    "SX",
    "TC",
    "VI",
    "BL",
}


def _filter_na_features(geojson: dict[str, Any]) -> list[dict[str, Any]]:
    features = geojson.get("features", [])
    if not features:
        return []

    filtered = []
    for feature in features:
        props = feature.get("properties", {})
        iso = str(props.get("ISO", "")).upper()
        aff_iso = str(props.get("AFF_ISO", "")).upper()
        if iso in NA_ISO_CODES or aff_iso in NA_ISO_CODES:
            filtered.append(feature)

    if filtered:
        print(f"  OK: Land features filtered to {len(filtered)} of {len(features)} entries")
        return filtered

    print("  WARN: No NA features matched; using full landmask")
    return features


def load_land_geometry(config: dict[str, Any], data_raw: Path):
    coastline_path = data_raw / config.get("coastline", {}).get("cache_geojson", "coastline.geojson")
    project_root = Path(config.get("project_root", data_raw.parent))
    generalized_path = project_root / "downloads" / "World_Countries_(Generalized).geojson"
    source_label = None
    source_path = None
    cache_path = data_raw / "landmask_na.wkb"

    cache_key = str(cache_path.resolve())
    cached = _LAND_CACHE.get(cache_key)
    if cached is not None:
        return cached

    if coastline_path.exists():
        source_label = "coastline"
        source_path = coastline_path
        geojson = json.loads(coastline_path.read_text(encoding="utf-8"))
    elif generalized_path.exists():
        source_label = "generalized"
        source_path = generalized_path
        geojson = json.loads(generalized_path.read_text(encoding="utf-8"))
    else:
        raw_cache_path = data_raw / config["boundaries"]["cache_geojson"]
        if not raw_cache_path.exists():
            raw_cache_path = download_world_countries_geojson(config, data_raw)
        source_label = "full"
        source_path = raw_cache_path
        geojson = json.loads(raw_cache_path.read_text(encoding="utf-8"))

    if source_path and cache_path.exists():
        cache_is_fresh = cache_path.stat().st_mtime >= source_path.stat().st_mtime
        if cache_is_fresh:
            try:
                cached_land = prep(wkb.loads(cache_path.read_bytes()))
                _LAND_CACHE[cache_key] = cached_land
                print(f"  OK: Landmask cache hit = {cache_path.name}")
                return cached_land
            except Exception:
                print("  WARN: Landmask cache load failed; rebuilding")

    if source_label:
        print(f"  OK: Landmask source = {source_label}")
    features = _filter_na_features(geojson)
    polygons = [shape(feature["geometry"]) for feature in features]
    land = unary_union(polygons)
    try:
        cache_path.write_bytes(wkb.dumps(land))
        print(f"  OK: Landmask cache saved = {cache_path.name}")
    except Exception:
        print("  WARN: Failed to write landmask cache")

    prepared = prep(land)
    _LAND_CACHE[cache_key] = prepared
    return prepared
