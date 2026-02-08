# Hurricane Model Demo

## Quick start
1. Double-click `run_app.bat`.
2. Open http://127.0.0.1:8000 in a browser if it does not open automatically.
3. Fill in inputs and click **Generate Scenarios**.
4. Use **Open Track Viewer** to visualize results.

## Notes
- The first run can take longer while land geometry and IBTrACS data load.
- Outputs are written to `outputs/run_<id>/` with a `run_manifest.json` listing all scenarios.
- The Track Viewer supports run IDs. Paste `run_<id>` into the input or open `/viewer?run_id=run_<id>`.

## Requirements
- Windows 10/11
- Python 3.10+ with dependencies installed

## If the server is already running
- Close the terminal window running the server before starting a new one.
