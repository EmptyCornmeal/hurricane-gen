# Hurricane Scenario Generator (MVP)

This package generates synthetic but physically plausible hurricane scenarios for underwriting stress testing. It is not an operational forecast model.

## Quick start

1. Create a virtual environment and install dependencies

```
python -m venv .venv
\.\.venv\Scripts\python.exe -m pip install -e HurricaneModel
```

2. Fetch data once (for offline mode)

```
python -m hurricane_model.cli fetch-data
```

3. Generate a scenario

```
python -m hurricane_model.cli generate \
  --landfall-lat 40.7 \
  --landfall-lon -74.0 \
  --category 3 \
  --landfall-datetime 2025-09-15T18:00 \
  --n-candidates 200 \
  --seed 42
```

Outputs are written to:

```
outputs/{scenario_id}/
```

## Local web app (recommended)

Start the local app and open the UI:

```
run_app.bat
```

This launches a local API server and opens the browser at:

```
http://127.0.0.1:8000/
```

Use the UI to generate scenarios, watch live logs, and open the track viewer.

## Offline mode

Downloaded data are cached under:

```
data/raw/
data/processed/
```

If the cache exists, the system will not re-download data. You can disconnect after running `fetch-data`.

## Tests

```
pytest -q
```
