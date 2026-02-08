# Hurricane Scenario Generator: Full Context + Request for Second Opinion

## Purpose
I want a differing opinion on the current state and next steps for a hurricane scenario generator. Please review the full context, current goals, and issues, then provide recommendations and critiques.

## High-Level Goal
Build a professional-grade hurricane scenario generator for catastrophe analysts that behaves like a web tool (no Python CLI needed for users). The tool should:
- Let analysts enter scenario inputs in a UI.
- Run generation in the background with live progress logs.
- Produce and surface outputs automatically.
- Provide a track viewer for visualization.
- Be deterministic (seeded), offline-capable if needed, and audit-friendly.

## Core Philosophy (Do Not Change)
Each synthetic hurricane is a counterfactual historical storm.
- Use a real IBTrACS storm as the template (full lifecycle).
- Preserve natural characteristics: genesis location/timing, track curvature/shape, translation speed patterns, intensity evolution shape.
- Controlled morphing:
  - Track: translate to align closest approach with target, optional small rotation, time-warp to match landfall datetime.
  - Intensity: use analog vmax(t) curve as prior, scale to hit target category at landfall, enforce RI caps, inland decay after landfall.
- Result is a full lifecycle storm: genesis to intensification to landfall to decay.
- Not a physics-based NWP model.
- This is analog-based stochastic morphing, standard cat modeling approach.

## What We Have Built (Current v1)
- IBTrACS analog track selection with ocean-side approach filtering.
- Track perturbation (translation/rotation/time warping).
- Constrained intensity generation hitting target categories.
- Full time-series outputs: CSV/Parquet/GeoJSON.
- Per-timestep hurricane category attribution.
- Multiple GeoJSON formats (LineString, Points, Segments).
- Interactive track viewer with category-based symbology.
- Offline data operation (IBTrACS, coastlines, land boundaries).
- Deterministic replay with seed.
- CLI interface.

## Data Ingestion Fix (Important)
The IBTrACS lines dataset produced short tracks (often 2 points). We switched to IBTrACS points ingestion:
- Load points shapefile.
- Group by SID, order by ISO_TIME.
- Build track coords, iso_time, vmax, pmin.
- Config defaults updated to use points dataset.
- Now track geometry length matches CSV length.

## Immediate Priority Features We Implemented
### 1) QA Plots
- Added track map PNG and intensity time series PNG.
- Saved alongside outputs for visual QA.

### 2) Geometric Swath (Simple Buffer)
- Buffer around track in local km space.
- Export as GeoJSON for QA visualization.
- Note: This is not a physical wind swath.

### 3) Scenario Registry
- SQLite registry for scenarios with metadata.
- CLI commands to list and describe scenarios.

### 4) Local Web App (New)
- FastAPI backend on localhost.
- UI launches generation with live logs via SSE.
- Viewer can load scenario outputs by ID.
- One-click launcher script to start API and open browser.

## Current Structure (Key Files)
- hurricane_model/api.py: FastAPI server, background job runner, SSE logs, file endpoints.
- ui/index.html: form-based scenario UI (now launches runs, shows live logs).
- ui/viewer.html: loads GeoJSON by scenario ID.
- run_app.bat: launches local server and opens UI.

## Current Usability Goals
- Analysts should never run Python directly.
- All scenario generation is done through the UI.
- Live progress logging with time and stage info.
- Post-run: open viewer or download outputs.
- Keep outputs in the usual outputs/ folder.

## Current Problems and Observations
1) UI corruption issues occurred (CSS/HTML/script blocks duplicated in the file). We rewrote the UI file completely using PowerShell to avoid broken HTML.
2) The UI is now rendering, but we had broken HTML in the past that showed raw script text at the bottom.
3) When running via the UI, a UnicodeEncodeError occurred:
   - Cause: console encoding could not print non-ASCII checkmark characters.
   - Fix: replaced checkmarks and warning symbols with ASCII in all print statements.
4) We added per-stage timing in the API logs, but we want guidance on the best way to do this for performance profiling.
5) The UI should provide a console-like progress view that gives the user confidence the job is running (these can take 5-10 minutes).
6) We want a different opinion on architecture, usability flow, and cleanup priorities.

## Specific Requests for Claude
1) Provide a critical review of the current architecture:
   - Local FastAPI server + static UI + CLI subprocess approach.
   - Strengths/weaknesses and alternatives.
2) Provide recommendations on best practices for:
   - Logging progress and per-stage timings.
   - User feedback and long-running jobs.
   - Error handling and recovery.
3) Suggest improvements to the UI flow to better serve analysts.
4) Provide a cleanup roadmap for the project structure:
   - What should stay, what can go, what should be reorganized.
5) Identify any technical risks or pitfalls with local web app deployment.

## Additional Notes
- Offline operation is preferred, but internal network access is ok.
- The team wants a web-tool feel without installing a heavy app.
- We are not modeling surge or rainfall; hazard scenario only.
- Determinism and auditability are non-negotiable.

## Desired Outcome
A clear, actionable second opinion on how to harden the tool and make it production-ready for internal analysts.
