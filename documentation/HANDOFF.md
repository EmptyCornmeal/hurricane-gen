# Hurricane Scenario Generator - Handoff Context (Full)

## Purpose
Provide a complete, self-contained briefing on the hurricane scenario generator for external review. This write-up is intended to replace the need for uploading the full repo and should allow a reviewer to understand goals, architecture, data flow, outputs, known issues, and next steps.

## High-Level Goal
Build a professional-grade hurricane scenario generator for catastrophe analysts that behaves like a web tool (no Python CLI required for end users). Key properties:
- Deterministic runs (seeded), audit-friendly, and offline-capable after initial data cache.
- Analysts enter landfall inputs in a UI, run scenarios in the background with live logs, and view outputs.
- Each synthetic storm is a counterfactual historical storm derived from a real IBTrACS analog.

## Core Philosophy (Do Not Change)
- Each synthetic hurricane is a counterfactual historical storm.
- Use a real IBTrACS storm as the template (full lifecycle).
- Preserve natural characteristics: genesis location/timing, track curvature/shape, translation speed patterns, intensity evolution shape.
- Controlled morphing:
  - Track: translate to align closest approach with target, optional small rotation, time-warp to match landfall datetime.
  - Intensity: use analog vmax(t) curve as prior, scale to hit target category at landfall, enforce RI caps, inland decay after landfall.
- Result is a full lifecycle storm: genesis to intensification to landfall to decay.
- Not a physics-based NWP model; it is analog-based stochastic morphing.

## Repository Layout
Root: C:\Users\myles\Desktop\hurricane-model

Main codebase:
- HurricaneModel/
  - hurricane_model/
    - api.py (local FastAPI server)
    - cli.py (CLI entry points)
    - scenario.py (scenario pipeline)
    - io/
      - ibtracs_arcgis.py (IBTrACS ingestion, points or lines)
      - boundaries.py (landmask loading)
      - download.py (ArcGIS downloads)
      - exporters.py (CSV/Parquet/GeoJSON outputs + JSON sanitization)
      - registry.py (SQLite scenario registry)
    - track/
      - analog.py (analog selection + approach filters)
      - perturb.py (translation + rotation)
      - landfall.py (landfall detection)
      - kinematics.py (heading/speed)
      - swath.py (geometric buffer swath)
    - intensity/
      - intensity.py (vmax/pmin generation)
      - constraints.py
      - wind_pressure.py
    - qa/
      - checks.py (speed/curvature/RI checks)
      - plots.py (track map + intensity time series)
  - configs/default.yaml (core config)
  - ui/
    - index.html (main UI)
    - viewer.html (Leaflet track viewer)
  - run_app.bat (launch API + open UI)
  - tests/ (schema, determinism, intensity, landfall, offline)

Design docs:
- documentation/PROJECT_DOCUMENTATION.md
- documentation/PROJECT_IMPLEMENTATION_CONTEXT.md
- HurricaneModel/documentation/PROBLEM_FOR_CLAUDE.md

## How To Run
### Local web app (recommended)
- run_app.bat
- Opens http://127.0.0.1:8000/

UI flow:
- Enter landfall lat/lon, category, landfall datetime, candidates, seed.
- Choose output formats (CSV, Parquet, GeoJSON line/points/segments).
- Click Generate Scenarios.
- Live logs stream via SSE.
- On completion: Open Track Viewer or Download Outputs.

### CLI (developer use)
- Generate scenario:
  python -m hurricane_model.cli generate --landfall-lat 40.7 --landfall-lon -74.0 --category 3 --landfall-datetime 2025-09-15T18:00 --n-candidates 200 --seed 42

- Download data:
  python -m hurricane_model.cli fetch-data

## Data Sources
Primary historical tracks:
- IBTrACS via ArcGIS FeatureServer (lines), but current default uses points shapefile.
- default.yaml uses points:
  - ibtracs.use_points: true
  - points_dir: ibtracs_points
  - points_shp: IBTrACS.ALL.list.v04r01.points.shp

Landmask:
- ArcGIS World_Countries FeatureServer
- Optional coastline.geojson in data/raw overrides boundary polygons.

Offline mode:
- data/raw and data/processed are used as cache.
- After initial download or manual placement, data can be used offline.

## Scenario Generation Pipeline
Entry: hurricane_model.scenario.generate_scenarios()

1) Load config + RNG
2) Load land geometry
3) Load IBTrACS tracks (points by default)
4) Select analogs near target (distance + approach filters)
5) Perturb track (translate + small rotation)
6) Detect landfall index
7) Time-warp to align landfall datetime
8) Generate intensity (scale analog prior, apply RI caps + inland decay)
9) Compute heading + forward speed
10) Add environmental placeholders
11) QA checks (speed, curvature, intensification)
12) Export outputs (CSV/Parquet/GeoJSON) + metadata JSON
13) Generate QA plots + geometric swath
14) Register scenario in SQLite registry

## Outputs
Written under HurricaneModel/outputs/{scenario_id}/
- track.csv
- track.parquet
- track.geojson
- track_points.geojson (optional)
- track_segments.geojson (optional)
- track_swath.geojson (geometric buffer)
- scenario_metadata.json
- track_map.png (QA)
- intensity_timeseries.png (QA)

### Track Schema (CSV/Parquet)
Required columns (see exporters.py):
- storm_id, time_utc, lat, lon
- vmax_kt, pmin_mb
- rmw_km
- r34_ne_km, r34_se_km, r34_sw_km, r34_nw_km
- r50_ne_km, r50_se_km, r50_sw_km, r50_nw_km
- r64_ne_km, r64_se_km, r64_sw_km, r64_nw_km
- heading_deg, forward_speed_kt
- landfall_flag, over_land_flag
- sst_c, shear_ms, rh_mid_pct, distance_to_land_km
- hur_cat, hur_label

### Metadata JSON
- scenario_id
- creation_timestamp
- target_landfall_point
- target_category
- landfall_datetime
- stress_test_flag
- seed
- analog_source_ids
- model_version

## Local Web API
Server: hurricane_model/api.py
Endpoints:
- GET / -> UI index
- GET /viewer -> track viewer
- POST /api/generate -> starts background job
- GET /api/jobs/{job_id} -> job status
- GET /api/jobs/{job_id}/events -> SSE log stream
- GET /api/scenarios/{scenario_id}/files
- GET /api/scenarios/{scenario_id}/file/{filename}
- GET /api/scenarios/{scenario_id}/download

The API runs the CLI generator via subprocess and streams log lines to the UI.
Stage timing is derived by detecting stage markers in log output.

## UI Behavior
- index.html: main form + run console.
- Uses SSE to stream logs from /api/jobs/{job_id}/events.
- Adds elapsed timestamps to each log line for operator confidence.
- After completion, can open viewer with scenario_id or download output zip.

Viewer:
- viewer.html loads track GeoJSON by scenario_id via API and displays in Leaflet.
- Supports Points, Segments, and LineString layers with category-based colors.

## Known Issues (Resolved)
- GeoJSON parse errors due to NaN values in metadata -> JSON sanitization added in exporters.py and swath.py.
- Matplotlib datetime issues -> fixed using pandas datetime conversion and matplotlib date handling in qa/plots.py.
- Unicode console errors -> non-ASCII checkmark icons replaced with ASCII logs.
- Track viewer load errors -> API endpoints and viewer load-by-scenario_id added.

## Known Risks / Open Issues
- Data volume and runtime for large n_candidates (can be 5-10 minutes).
- Local server uses subprocess for CLI; failure handling is minimal.
- Points-based IBTrACS ingestion depends on local points shapefile presence.
- Environmental and size attributes are placeholders (NaN), not yet modeled.

## Tests
- tests/test_schema.py
- tests/test_determinism.py
- tests/test_landfall.py
- tests/test_intensity.py
- tests/test_offline.py

Tests are minimal and use synthetic data, not full IBTrACS.

## Current Priorities
1) Harden the local web tool flow for analysts:
   - Better status recovery and error reporting.
   - Clearer progress/stage tracking and total elapsed time.
2) Improve architecture review:
   - Validate whether local FastAPI + static UI + CLI subprocess is the best approach.
3) Cleanup roadmap:
   - Clarify what should move into data/ vs outputs/ vs downloads/.
4) Expand environmental and size modeling.

## Specific Questions For Reviewer
1) Is the current architecture (local FastAPI + static UI + CLI subprocess) appropriate for internal analyst workflows? What would you change?
2) What is the best practice for progress logging and per-stage timing for long-running local jobs?
3) How should we design failure recovery and retry paths for the UI?
4) What should be the cleanup roadmap for project structure and packaging?
5) Any technical or product risks with offline-first deployment?

## Quick Files To Read First
- hurricane_model/scenario.py (pipeline)
- hurricane_model/io/ibtracs_arcgis.py (ingestion)
- hurricane_model/api.py (local app)
- ui/index.html (UI flow)
- ui/viewer.html (viewer)
- configs/default.yaml (defaults)
- documentation/PROJECT_DOCUMENTATION.md (design)
- documentation/PROBLEM_FOR_CLAUDE.md (summary request)
