"""Local web API for scenario generation and outputs."""

from __future__ import annotations

import asyncio
import json
import sys
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
import io
import zipfile
from fastapi.staticfiles import StaticFiles
import subprocess


PROJECT_ROOT = Path(__file__).resolve().parents[1]
UI_DIR = PROJECT_ROOT / "ui"
OUTPUTS_DIR = PROJECT_ROOT / "outputs"


@dataclass
class Job:
    job_id: str
    run_id: str
    status: str
    created_at: str
    logs: list[str] = field(default_factory=list)
    scenario_ids: list[str] = field(default_factory=list)
    error: str | None = None
    current_stage: str | None = None
    percent: float | None = None
    timings: dict[str, float] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)


app = FastAPI(title="Hurricane Scenario Generator")
app.mount("/static", StaticFiles(directory=UI_DIR), name="static")

JOBS: dict[str, Job] = {}


@app.get("/")
def index() -> FileResponse:
    return FileResponse(UI_DIR / "index.html")


@app.get("/favicon.ico")
def favicon() -> Response:
    return Response(status_code=204)


@app.get("/.well-known/appspecific/com.chrome.devtools.json")
def chrome_devtools_probe() -> JSONResponse:
    return JSONResponse({})


@app.get("/viewer")
def viewer() -> FileResponse:
    return FileResponse(UI_DIR / "viewer.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/generate")
def generate(payload: dict[str, Any]) -> JSONResponse:
    job_id = uuid.uuid4().hex
    run_id = f"run_{job_id}"
    job = Job(
        job_id=job_id,
        run_id=run_id,
        status="running",
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    JOBS[job_id] = job

    thread = threading.Thread(target=_run_job, args=(job, payload), daemon=True)
    thread.start()
    return JSONResponse({"job_id": job_id})


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str) -> JSONResponse:
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")
    with job.lock:
        return JSONResponse(
            {
                "job_id": job.job_id,
                "run_id": job.run_id,
                "status": job.status,
                "created_at": job.created_at,
                "logs_count": len(job.logs),
                "scenario_ids": job.scenario_ids,
                "error": job.error,
                "current_stage": job.current_stage,
                "percent": job.percent,
                "timings": job.timings,
            }
        )


@app.get("/api/jobs/{job_id}/events")
async def job_events(job_id: str) -> StreamingResponse:
    job = JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found")

    async def event_stream():
        last_index = 0
        while True:
            with job.lock:
                new_logs = job.logs[last_index:]
                status = job.status
            for line in new_logs:
                payload = json.dumps({"line": line})
                yield f"data: {payload}\n\n"
                last_index += 1
            if status in {"finished", "error"}:
                break
            await asyncio.sleep(0.5)

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@app.get("/api/scenarios/{scenario_id}/files")
def scenario_files(scenario_id: str) -> JSONResponse:
    scenario_dir = OUTPUTS_DIR / scenario_id
    if not scenario_dir.exists():
        raise HTTPException(status_code=404, detail="Scenario not found")
    files = [p.name for p in scenario_dir.iterdir() if p.is_file()]
    return JSONResponse({"scenario_id": scenario_id, "files": sorted(files)})


@app.get("/api/runs/{run_id}/manifest")
def run_manifest(run_id: str) -> JSONResponse:
    run_dir = OUTPUTS_DIR / run_id
    manifest_path = run_dir / "run_manifest.json"
    if not manifest_path.exists():
        raise HTTPException(status_code=404, detail="Run manifest not found")
    return JSONResponse(json.loads(manifest_path.read_text(encoding="utf-8")))


@app.get("/api/runs/{run_id}/scenarios/{scenario_id}/files")
def run_scenario_files(run_id: str, scenario_id: str) -> JSONResponse:
    scenario_dir = OUTPUTS_DIR / run_id / scenario_id
    if not scenario_dir.exists():
        raise HTTPException(status_code=404, detail="Scenario not found")
    files = [p.name for p in scenario_dir.iterdir() if p.is_file()]
    return JSONResponse({"scenario_id": scenario_id, "files": sorted(files)})


@app.get("/api/runs/{run_id}/scenarios/{scenario_id}/file/{filename}")
def run_scenario_file(run_id: str, scenario_id: str, filename: str) -> FileResponse:
    scenario_dir = OUTPUTS_DIR / run_id / scenario_id
    file_path = (scenario_dir / filename).resolve()
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    if OUTPUTS_DIR not in file_path.parents:
        raise HTTPException(status_code=400, detail="Invalid path")
    return FileResponse(file_path)


@app.get("/api/runs/{run_id}/download")
def run_download(run_id: str) -> StreamingResponse:
    run_dir = OUTPUTS_DIR / run_id
    if not run_dir.exists():
        raise HTTPException(status_code=404, detail="Run not found")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for path in run_dir.rglob("*"):
            if path.is_file():
                zip_file.write(path, arcname=path.relative_to(run_dir))
    buffer.seek(0)

    headers = {"Content-Disposition": f"attachment; filename={run_id}.zip"}
    return StreamingResponse(buffer, media_type="application/zip", headers=headers)


@app.get("/api/scenarios/{scenario_id}/file/{filename}")
def scenario_file(scenario_id: str, filename: str) -> FileResponse:
    scenario_dir = OUTPUTS_DIR / scenario_id
    file_path = (scenario_dir / filename).resolve()
    if not file_path.exists() or not file_path.is_file():
        raise HTTPException(status_code=404, detail="File not found")
    if OUTPUTS_DIR not in file_path.parents:
        raise HTTPException(status_code=400, detail="Invalid path")
    return FileResponse(file_path)


@app.get("/api/scenarios/{scenario_id}/download")
def scenario_download(scenario_id: str) -> StreamingResponse:
    scenario_dir = OUTPUTS_DIR / scenario_id
    if not scenario_dir.exists():
        raise HTTPException(status_code=404, detail="Scenario not found")

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
        for path in scenario_dir.rglob("*"):
            if path.is_file():
                zip_file.write(path, arcname=path.relative_to(scenario_dir))
    buffer.seek(0)

    headers = {"Content-Disposition": f"attachment; filename={scenario_id}.zip"}
    return StreamingResponse(buffer, media_type="application/zip", headers=headers)


def _run_job(job: Job, payload: dict[str, Any]) -> None:
    command = [
        sys.executable,
        "-m",
        "hurricane_model.cli",
        "generate",
        "--landfall-lat",
        str(payload.get("landfall_lat")),
        "--landfall-lon",
        str(payload.get("landfall_lon")),
        "--category",
        str(payload.get("category")),
        "--landfall-datetime",
        str(payload.get("landfall_datetime")),
        "--n-candidates",
        str(payload.get("n_candidates")),
        "--n-output",
        str(payload.get("n_output") or payload.get("n_candidates")),
        "--run-id",
        job.run_id,
        "--seed",
        str(payload.get("seed")),
    ]

    outputs = payload.get("outputs", {})
    command.extend(
        [
            "--csv" if outputs.get("csv", True) else "--no-csv",
            "--parquet" if outputs.get("parquet", True) else "--no-parquet",
            "--geojson-line" if outputs.get("geojson_line", True) else "--no-geojson-line",
            "--geojson-points" if outputs.get("geojson_points", True) else "--no-geojson-points",
            "--geojson-segments" if outputs.get("geojson_segments", True) else "--no-geojson-segments",
        ]
    )

    process = subprocess.Popen(
        command,
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
    )

    scenario_ids: list[str] = []
    def append_log(text: str) -> None:
        with job.lock:
            job.logs.append(text)

    def parse_progress(line: str) -> None:
        payload = json.loads(line)
        stage = payload.get("stage")
        message = payload.get("message", "")
        percent = payload.get("percent")
        log_line = f"PROGRESS: {stage} - {message}".strip()
        with job.lock:
            job.current_stage = stage
            job.percent = float(percent) if percent is not None else None
            job.logs.append(log_line)

    def parse_timing(line: str) -> None:
        payload = json.loads(line)
        stage = payload.get("stage")
        elapsed = payload.get("elapsed")
        if stage is None or elapsed is None:
            return
        with job.lock:
            job.timings[stage] = float(elapsed)
            job.logs.append(f"TIMING: {stage} took {float(elapsed):.2f}s")

    def parse_error(line: str) -> None:
        payload = json.loads(line)
        stage = payload.get("stage")
        error = payload.get("error", "")
        with job.lock:
            job.error = error or job.error
            job.logs.append(f"ERROR: {stage} - {error}")

    def stdout_reader() -> None:
        if not process.stdout:
            return
        for line in process.stdout:
            line = line.rstrip()
            append_log(line)
            if "Exporting to:" in line:
                parts = line.split("Exporting to:")[-1].strip()
                scenario_id = Path(parts).name
                scenario_ids.append(scenario_id)

    def stderr_reader() -> None:
        if not process.stderr:
            return
        for line in process.stderr:
            line = line.rstrip()
            if line.startswith("PROGRESS:"):
                parse_progress(line[len("PROGRESS:"):])
            elif line.startswith("TIMING:"):
                parse_timing(line[len("TIMING:"):])
            elif line.startswith("ERROR:"):
                parse_error(line[len("ERROR:"):])
            else:
                append_log(line)

    stdout_thread = threading.Thread(target=stdout_reader, daemon=True)
    stderr_thread = threading.Thread(target=stderr_reader, daemon=True)
    stdout_thread.start()
    stderr_thread.start()
    return_code = process.wait()
    stdout_thread.join()
    stderr_thread.join()
    with job.lock:
        job.scenario_ids = scenario_ids
        if return_code == 0:
            job.status = "finished"
        else:
            job.status = "error"
            job.error = job.error or f"Process exited with code {return_code}"


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("hurricane_model.api:app", host="127.0.0.1", port=8000, reload=False)
