"""Download and cache external datasets for offline use."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Iterable

import requests

USER_AGENT = "hurricane-model/0.1"
TIMEOUT = (10, 60)


def _request_json(urls: str | list[str], params: dict[str, Any], attempts: int = 3) -> dict[str, Any]:
    last_error: Exception | None = None
    headers = {"User-Agent": USER_AGENT}
    url_list = [urls] if isinstance(urls, str) else urls

    for url in url_list:
        for attempt in range(attempts):
            try:
                response = requests.get(url, params=params, headers=headers, timeout=TIMEOUT)
                response.raise_for_status()
                return response.json()
            except requests.RequestException as exc:
                last_error = exc
                time.sleep(2**attempt)

    raise RuntimeError(f"Failed to download data after {attempts} attempts: {last_error}")


def _write_geojson(path: Path, geojson: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    tmp_path.write_text(json.dumps(geojson), encoding="utf-8")
    tmp_path.replace(path)


def _chunked(values: Iterable[int], size: int) -> Iterable[list[int]]:
    chunk: list[int] = []
    for value in values:
        chunk.append(value)
        if len(chunk) >= size:
            yield chunk
            chunk = []
    if chunk:
        yield chunk


def download_world_countries_geojson(config: dict[str, Any], data_raw_dir: Path) -> Path:
    cache_path = data_raw_dir / config["boundaries"]["cache_geojson"]
    if cache_path.exists():
        return cache_path

    base_url = config["boundaries"]["url"].rstrip("/")
    features: list[dict[str, Any]] = []
    offset = 0

    while True:
        params = {
            "where": "1=1",
            "returnGeometry": "true",
            "outFields": "OBJECTID",
            "f": "geojson",
            "resultRecordCount": 500,
            "resultOffset": offset,
        }
        payload = _request_json(f"{base_url}/query", params=params)
        batch = payload.get("features", [])
        if not batch:
            break
        features.extend(batch)
        offset += 500

    geojson = {"type": "FeatureCollection", "features": features}
    _write_geojson(cache_path, geojson)
    return cache_path


def _validate_layer(layer_url: str) -> None:
    payload = _request_json(f"{layer_url}", params={"f": "json"})
    layer_type = payload.get("type")
    geometry_type = payload.get("geometryType") or ""
    if layer_type != "Feature Layer":
        raise RuntimeError(f"IBTrACS layer type mismatch: {layer_type}")
    if "Polyline" not in geometry_type:
        raise RuntimeError(f"IBTrACS geometry type mismatch: {geometry_type}")


def download_ibtracs_lines(config: dict[str, Any], data_raw_dir: Path) -> Path:
    cache_path = data_raw_dir / config["ibtracs"]["cache_geojson"]
    if cache_path.exists():
        return cache_path

    base_url = config["ibtracs"]["url"].rstrip("/")
    layer_url = f"{base_url}/0" if not base_url.endswith("/0") else base_url

    _validate_layer(layer_url)

    ids_payload = _request_json(
        f"{layer_url}/query",
        params={"where": "1=1", "returnIdsOnly": "true", "f": "json"},
    )
    object_ids = ids_payload.get("objectIds") or []
    features: list[dict[str, Any]] = []

    chunk_size = 100
    for chunk in _chunked(object_ids, chunk_size):
        params = {
            "objectIds": ",".join(str(value) for value in chunk),
            "outFields": "*",
            "returnGeometry": "true",
            "f": "geojson",
        }
        payload = _request_json(f"{layer_url}/query", params=params)
        batch = payload.get("features", [])
        features.extend(batch)

    geojson = {"type": "FeatureCollection", "features": features}
    _write_geojson(cache_path, geojson)
    return cache_path


def ensure_data_local(config: dict[str, Any], data_raw_dir: Path) -> dict[str, Path]:
    data_raw_dir.mkdir(parents=True, exist_ok=True)
    boundaries_path = download_world_countries_geojson(config, data_raw_dir)
    ibtracs_path = download_ibtracs_lines(config, data_raw_dir)

    return {"boundaries": boundaries_path, "ibtracs": ibtracs_path}
