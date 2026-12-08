from __future__ import annotations

import io
import math
import os
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from src.auditing.audit import audit_experiment
from src.statistics.missingness_sensitivity import (
    build_sensitivity_grid,
    find_treatment_tipping_point,
    run_mnar_sensitivity,
)

APP_VERSION = "0.2.0"
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
MAX_ROWS = int(os.getenv("MAX_CSV_ROWS", "250000"))
ALLOWED_COLUMNS = {"assigned_treatment", "converted", "exposed_treatment"}

app = FastAPI(
    title="Experiment Reliability API",
    version=APP_VERSION,
    description=(
        "Upload a randomized experiment CSV and receive complete-case inference, "
        "missing-outcome identification bounds, transparent data-quality diagnostics, "
        "and optional pattern-mixture sensitivity analysis. Uploaded data are "
        "processed in memory and are not persisted by this API."
    ),
)

origins = [x.strip() for x in os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
).split(",") if x.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe(v) for v in value]
    if hasattr(value, "item"):
        return _json_safe(value.item())
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def _validate_frame(frame: pd.DataFrame) -> None:
    if frame.empty:
        raise HTTPException(status_code=422, detail="The CSV contains no data rows.")
    if len(frame) > MAX_ROWS:
        raise HTTPException(
            status_code=413,
            detail=f"The CSV exceeds the {MAX_ROWS:,}-row limit.",
        )
    if frame.columns.duplicated().any():
        raise HTTPException(status_code=422, detail="The CSV contains duplicate column names.")

    required = {"assigned_treatment", "converted"}
    missing = required - set(frame.columns)
    if missing:
        raise HTTPException(
            status_code=422,
            detail=f"Missing required columns: {', '.join(sorted(missing))}.",
        )
    unexpected = set(frame.columns) - ALLOWED_COLUMNS
    if unexpected:
        raise HTTPException(
            status_code=422,
            detail=(
                "Unsupported columns: " + ", ".join(sorted(unexpected))
                + ". Accepted columns are assigned_treatment, converted, "
                "and optional exposed_treatment."
            ),
        )

    for column in ("assigned_treatment", "exposed_treatment"):
        if column in frame:
            numeric = pd.to_numeric(frame[column], errors="coerce")
            if numeric.isna().any() or not numeric.isin([0, 1]).all():
                raise HTTPException(
                    status_code=422,
                    detail=f"Column '{column}' must contain only 0/1 values with no missing values.",
                )
            frame[column] = numeric.astype(int)

    outcome = pd.to_numeric(frame["converted"], errors="coerce")
    invalid_text = frame["converted"].notna() & outcome.isna()
    if invalid_text.any() or not outcome.dropna().isin([0, 1]).all():
        raise HTTPException(
            status_code=422,
            detail="Column 'converted' must contain only 0/1 values or blank values for missing outcomes.",
        )
    frame["converted"] = outcome

    if not (frame["assigned_treatment"] == 0).any() or not (frame["assigned_treatment"] == 1).any():
        raise HTTPException(
            status_code=422,
            detail="Both control (0) and treatment (1) assignments must be present.",
        )


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "experiment-reliability-api", "version": APP_VERSION}


@app.post("/api/audit")
async def audit_csv(
    file: UploadFile = File(...),
    expected_allocation_ratio: float = Query(0.5, gt=0, lt=1),
    alpha: float = Query(0.05, gt=0, lt=1),
    control_missing_conversion_rate: float | None = Query(default=None, ge=0, le=1),
    treatment_missing_conversion_rate: float | None = Query(default=None, ge=0, le=1),
) -> JSONResponse:
    if not math.isfinite(alpha) or not 0 < alpha < 1:
        raise HTTPException(status_code=422, detail="alpha must be finite and between 0 and 1 (exclusive).")
    if not math.isfinite(expected_allocation_ratio) or not 0 < expected_allocation_ratio < 1:
        raise HTTPException(status_code=422, detail="expected_allocation_ratio must be finite and between 0 and 1 (exclusive).")

    sensitivity_requested = (
        control_missing_conversion_rate is not None
        or treatment_missing_conversion_rate is not None
    )
    if sensitivity_requested and (
        control_missing_conversion_rate is None
        or treatment_missing_conversion_rate is None
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                "Provide both control_missing_conversion_rate and "
                "treatment_missing_conversion_rate to run sensitivity analysis."
            ),
        )
    for name, value in (
        ("control_missing_conversion_rate", control_missing_conversion_rate),
        ("treatment_missing_conversion_rate", treatment_missing_conversion_rate),
    ):
        if value is not None and (not math.isfinite(value) or not 0 <= value <= 1):
            raise HTTPException(
                status_code=422,
                detail=f"{name} must be finite and between 0 and 1 (inclusive).",
            )

    filename = Path(file.filename or "upload.csv").name
    if Path(filename).suffix.lower() != ".csv":
        raise HTTPException(status_code=415, detail="Upload a .csv file.")
    if file.content_type not in {"text/csv", "application/vnd.ms-excel", "application/octet-stream", None}:
        raise HTTPException(status_code=415, detail="The uploaded file must be a CSV.")

    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Maximum upload size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not raw.strip():
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")

    try:
        frame = pd.read_csv(io.BytesIO(raw))
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"Could not parse CSV: {exc}") from exc

    _validate_frame(frame)
    try:
        report = audit_experiment(
            frame,
            expected_allocation_ratio=expected_allocation_ratio,
            alpha=alpha,
        )
        if sensitivity_requested:
            # Explicit user-supplied assumptions are required; the API never
            # silently imputes missing binary outcomes or chooses defaults.
            assert control_missing_conversion_rate is not None
            assert treatment_missing_conversion_rate is not None
            report["sensitivity_analysis"] = {
                "assumption_scenario": run_mnar_sensitivity(
                    frame,
                    control_missing_conversion_rate=control_missing_conversion_rate,
                    treatment_missing_conversion_rate=treatment_missing_conversion_rate,
                ),
                "tipping_point": find_treatment_tipping_point(
                    frame,
                    control_missing_conversion_rate=control_missing_conversion_rate,
                ),
                "grid": build_sensitivity_grid(frame),
            }
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    report.update({
        "file_name": filename,
        "rows_received": int(len(frame)),
        "columns_received": list(frame.columns),
        "missing_outcomes": int(frame["converted"].isna().sum()),
        "privacy": "Processed in memory; this API does not persist uploaded CSV data.",
    })
    return JSONResponse(content=_json_safe(report))
