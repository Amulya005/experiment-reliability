from __future__ import annotations

import csv
import io
from threading import BoundedSemaphore
from functools import wraps
import json
import math
import os
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .examples import hillstrom_available, router as examples
from .limits import RequestLimits, limit
from src.auditing.audit import audit_experiment
from src.auditing.multi_arm_audit import audit_multi_arm_experiment
from src.auditing.independent_audit import (
    build_independent_second_opinion,
    build_participant_unit_audit,
    build_reproducibility_manifest,
)
from src.statistics.multi_arm import run_multi_arm_mnar_sensitivity
from src.statistics.multi_arm_randomization import run_multi_arm_randomization_test
from src.statistics.missingness_sensitivity import (
    build_sensitivity_grid,
    find_treatment_tipping_point,
    run_mnar_sensitivity,
)

APP_VERSION = "0.4.0"
MAX_UPLOAD_BYTES = limit("MAX_UPLOAD_BYTES", 10 * 1024 * 1024)
MAX_ROWS = limit("MAX_CSV_ROWS", 250000)
MAX_ARMS = limit("MAX_ARMS", 12)
MAX_STRATA = limit("MAX_STRATA", 100)
MAX_WORK = limit("MAX_RANDOMIZATION_WORK", 120_000_000)
SLOTS = BoundedSemaphore(limit("MAX_CONCURRENT_AUDITS", 2))
BINARY_COLUMNS = {"assigned_treatment", "converted", "exposed_treatment", "stratum", "participant_id"}
MULTI_ARM_COLUMNS = {"assigned_arm", "converted", "exposed_arm", "stratum", "participant_id"}

app = FastAPI(
    title="Experiment Reliability API",
    version=APP_VERSION,
    description=(
        "Upload a randomized experiment CSV and receive complete-case inference, "
        "missing-outcome identification bounds, transparent data-quality diagnostics, "
        "optional pattern-mixture sensitivity analysis, and native multi-arm comparisons. Uploaded data are "
        "analyzed per request without a dataset store. Multipart parsing can use temporary disk space."
    ),
)

origins = [x.strip() for x in os.getenv(
    "CORS_ORIGINS",
    "http://localhost:5173,http://127.0.0.1:5173,http://localhost:5174,http://127.0.0.1:5174"
).split(",") if x.strip()]
if "*" in origins:
    raise ValueError("Configure explicit CORS origins")
app.include_router(examples)
app.add_middleware(RequestLimits, max_bytes=MAX_UPLOAD_BYTES)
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


def _validate_frame(frame: pd.DataFrame) -> str:
    if frame.empty:
        raise HTTPException(status_code=422, detail="The CSV contains no data rows.")
    if len(frame) > MAX_ROWS:
        raise HTTPException(status_code=413, detail=f"The CSV exceeds the {MAX_ROWS:,}-row limit.")
    if frame.columns.duplicated().any():
        raise HTTPException(status_code=422, detail="The CSV contains duplicate column names.")

    if "participant_id" in frame.columns:
        participant_ids = frame["participant_id"]
        if participant_ids.isna().any():
            raise HTTPException(status_code=422, detail="Column 'participant_id' must contain nonblank randomized-unit identifiers.")
        participant_ids = participant_ids.astype(str).str.strip()
        if participant_ids.eq("").any():
            raise HTTPException(status_code=422, detail="Column 'participant_id' must contain nonblank randomized-unit identifiers.")
        frame["participant_id"] = participant_ids

    is_multi_arm = "assigned_arm" in frame.columns
    if is_multi_arm:
        if "assigned_treatment" in frame.columns or "exposed_treatment" in frame.columns:
            raise HTTPException(status_code=422, detail="Use either assigned_arm/exposed_arm or assigned_treatment/exposed_treatment; do not mix schemas.")
        missing = {"assigned_arm", "converted"} - set(frame.columns)
        if missing:
            raise HTTPException(status_code=422, detail=f"Missing required columns: {', '.join(sorted(missing))}.")
        unexpected = set(frame.columns) - MULTI_ARM_COLUMNS
        if unexpected:
            raise HTTPException(status_code=422, detail="Unsupported multi-arm columns: " + ", ".join(sorted(unexpected)) + ". Accepted columns are assigned_arm, converted, and optional exposed_arm/stratum.")
        labels = frame["assigned_arm"]
        if labels.isna().any():
            raise HTTPException(status_code=422, detail="Column 'assigned_arm' must not contain missing labels.")
        frame["assigned_arm"] = labels.astype(str).str.strip()
        if (frame["assigned_arm"] == "").any():
            raise HTTPException(status_code=422, detail="Column 'assigned_arm' must not contain blank labels.")
        if frame["assigned_arm"].nunique() < 3:
            raise HTTPException(status_code=422, detail="Multi-arm mode requires at least three distinct assigned_arm labels.")
        if "exposed_arm" in frame.columns:
            exposure = frame["exposed_arm"]
            if exposure.isna().any():
                raise HTTPException(status_code=422, detail="Column 'exposed_arm' must not contain missing labels.")
            frame["exposed_arm"] = exposure.astype(str).str.strip()
            if (frame["exposed_arm"] == "").any():
                raise HTTPException(status_code=422, detail="Column 'exposed_arm' must contain nonblank observed delivery labels.")
        if "stratum" in frame.columns:
            strata = frame["stratum"]
            if strata.isna().any():
                raise HTTPException(status_code=422, detail="Column 'stratum' must not contain missing labels.")
            frame["stratum"] = strata.astype(str).str.strip()
            if (frame["stratum"] == "").any():
                raise HTTPException(status_code=422, detail="Column 'stratum' must contain nonblank labels.")
    else:
        required = {"assigned_treatment", "converted"}
        missing = required - set(frame.columns)
        if missing:
            raise HTTPException(status_code=422, detail=f"Missing required columns: {', '.join(sorted(missing))}.")
        unexpected = set(frame.columns) - BINARY_COLUMNS
        if unexpected:
            raise HTTPException(status_code=422, detail="Unsupported columns: " + ", ".join(sorted(unexpected)) + ". Accepted columns are assigned_treatment, converted, and optional exposed_treatment/stratum.")
        for column in ("assigned_treatment", "exposed_treatment"):
            if column in frame:
                numeric = pd.to_numeric(frame[column], errors="coerce")
                if numeric.isna().any() or not numeric.isin([0, 1]).all():
                    raise HTTPException(status_code=422, detail=f"Column '{column}' must contain only 0/1 values with no missing values.")
                frame[column] = numeric.astype(int)
        if "stratum" in frame.columns:
            strata = frame["stratum"]
            if strata.isna().any():
                raise HTTPException(status_code=422, detail="Column 'stratum' must not contain missing labels.")
            frame["stratum"] = strata.astype(str).str.strip()
            if (frame["stratum"] == "").any():
                raise HTTPException(status_code=422, detail="Column 'stratum' must contain nonblank labels.")
        if not (frame["assigned_treatment"] == 0).any() or not (frame["assigned_treatment"] == 1).any():
            raise HTTPException(status_code=422, detail="Both control (0) and treatment (1) assignments must be present.")

    outcome = pd.to_numeric(frame["converted"], errors="coerce")
    invalid_text = frame["converted"].notna() & outcome.isna()
    if invalid_text.any() or not outcome.dropna().isin([0, 1]).all():
        raise HTTPException(status_code=422, detail="Column 'converted' must contain only 0/1 values or blank values for missing outcomes.")
    frame["converted"] = outcome
    return "multi_arm" if is_multi_arm else "binary"


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "experiment-reliability-api", "version": APP_VERSION}


@app.get("/api/ready")
def ready():
    if not SLOTS.acquire(blocking=False):
        raise HTTPException(503, "Analysis capacity reached.")
    SLOTS.release()
    return {"status": "ready", "hillstrom_available": hillstrom_available(),
            "max_upload_bytes": MAX_UPLOAD_BYTES, "max_rows": MAX_ROWS}


@app.exception_handler(RequestValidationError)
async def invalid_settings(request, exc):
    return JSONResponse({"detail": "Check the upload and analysis parameter types and ranges."},
                        status_code=422)


def bounded_worker(fn):
    # A timed-out HTTP request cannot cancel an already running native calculation.
    # Retain its slot until the worker actually returns.
    @wraps(fn)
    def run(*args, **kwargs):
        if not SLOTS.acquire(blocking=False):
            raise HTTPException(503, "Analysis capacity reached. Retry shortly.")
        try:
            return fn(*args, **kwargs)
        finally:
            SLOTS.release()
    return run


def parse_csv(raw):
    try:
        if b"\x00" in raw:
            raise ValueError
        reader = csv.reader(io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig", newline=""),
                            strict=True)
        header = next(reader, [])
        if len(set(header)) != len(header):
            raise HTTPException(422, "The CSV contains duplicate column names.")
        if not header or len(header) > 5 or any(not h or len(h) > 64 for h in header):
            raise HTTPException(422, "Expected one to five named CSV columns.")
        for index, row in enumerate(reader, 1):
            if index > MAX_ROWS:
                raise HTTPException(413, f"The CSV exceeds the {MAX_ROWS:,}-row limit.")
            if row and (len(row) != len(header) or any(len(cell) > 256 for cell in row)):
                raise HTTPException(422, "Check row widths and the 256-character cell limit.")
        return pd.read_csv(io.BytesIO(raw), dtype={"participant_id": "string"})
    except (csv.Error, UnicodeError, ValueError) as exc:
        raise HTTPException(422, "Could not parse CSV. Use UTF-8 and consistent quoting.") from exc


@app.post("/api/audit")
@bounded_worker
def audit_csv(
    file: UploadFile = File(...),
    expected_allocation_ratio: float = Query(0.5, gt=0, lt=1),
    expected_allocation_by_stratum: str | None = Query(default=None),
    alpha: float = Query(0.05, gt=0, lt=1),
    control_missing_conversion_rate: float | None = Query(default=None, ge=0, le=1),
    treatment_missing_conversion_rate: float | None = Query(default=None, ge=0, le=1),
    control_arm: str | None = Query(default=None),
    expected_arm_allocation: str | None = Query(default=None),
    missing_conversion_rates: str | None = Query(default=None),
    allocation_design: str = Query(default="independent"),
    randomization_inference: bool = Query(default=False),
    randomization_method: str = Query(default="auto"),
    randomization_resamples: int = Query(default=9_999, ge=1, le=1_000_000),
    randomization_seed: int = Query(default=20261210, ge=0),
    randomization_max_exact_assignments: int = Query(default=100_000, ge=1, le=1_000_000),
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

    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"Maximum upload size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    if not raw.strip():
        raise HTTPException(status_code=422, detail="The uploaded file is empty.")

    frame = parse_csv(raw)
    schema_mode = _validate_frame(frame)
    strata = frame["stratum"].nunique() if "stratum" in frame else 1
    arms = frame["assigned_arm"].nunique() if schema_mode == "multi_arm" else 2
    if arms > MAX_ARMS or strata > MAX_STRATA:
        raise HTTPException(413, f"Limit exceeded. Use at most {MAX_ARMS} arms and {MAX_STRATA} strata.")
    if randomization_inference and schema_mode != "binary":
        groups = strata if allocation_design in {"stratified_independent", "blocked_fixed_size"} else 1
        # Exact and automatic modes enumerate only when the support fits this cap.
        budget = MAX_WORK // (arms * (len(frame) + 10*groups))
        if budget < 1 or (randomization_method != "exact" and randomization_resamples > budget):
            raise HTTPException(422, f"Randomization work limit. Reduce rows or use at most {budget} draws.")
        randomization_max_exact_assignments = min(randomization_max_exact_assignments, budget)
    allocation_by_stratum = None
    if expected_allocation_by_stratum is not None:
        if schema_mode != "binary":
            raise HTTPException(status_code=422, detail="expected_allocation_by_stratum is supported for binary assigned_treatment data only.")
        if allocation_design not in {"stratified_independent", "blocked_fixed_size"}:
            raise HTTPException(status_code=422, detail="expected_allocation_by_stratum requires a stratified or blocked allocation design.")
        if "stratum" not in frame.columns:
            raise HTTPException(status_code=422, detail="expected_allocation_by_stratum requires a stratum column.")
        try:
            allocation_by_stratum_raw = json.loads(expected_allocation_by_stratum)
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=422, detail=f"expected_allocation_by_stratum is invalid JSON: {exc.msg}.") from exc
        if not isinstance(allocation_by_stratum_raw, dict):
            raise HTTPException(status_code=422, detail="expected_allocation_by_stratum must be a JSON object mapping every stratum label to a treatment share.")
        try:
            allocation_by_stratum = {
                str(key): float(value) for key, value in allocation_by_stratum_raw.items()
                if not isinstance(value, bool)
            }
            if len(allocation_by_stratum) != len(allocation_by_stratum_raw):
                raise ValueError("Boolean treatment shares are not valid.")
        except (TypeError, ValueError) as exc:
            raise HTTPException(status_code=422, detail="Every stratum-specific treatment share must be numeric.") from exc
        observed_strata = set(frame["stratum"].astype(str).unique())
        if set(allocation_by_stratum) != observed_strata:
            raise HTTPException(status_code=422, detail="expected_allocation_by_stratum keys must exactly match the observed stratum labels.")
        if any(not math.isfinite(value) or not 0 < value < 1 for value in allocation_by_stratum.values()):
            raise HTTPException(status_code=422, detail="Every stratum-specific treatment share must be finite and between 0 and 1 (exclusive).")
    try:
        if schema_mode == "multi_arm":
            if control_arm is None or not control_arm.strip():
                raise HTTPException(status_code=422, detail="Provide control_arm when using assigned_arm multi-arm data.")
            if sensitivity_requested:
                raise HTTPException(status_code=422, detail="Use missing_conversion_rates JSON for multi-arm sensitivity, not the two-arm rate parameters.")
            if expected_allocation_ratio != 0.5:
                raise HTTPException(status_code=422, detail="Use expected_arm_allocation JSON for multi-arm allocation; expected_allocation_ratio is only for binary mode.")
            try:
                allocation_map = json.loads(expected_arm_allocation) if expected_arm_allocation else None
                missing_rates_map = json.loads(missing_conversion_rates) if missing_conversion_rates else None
            except json.JSONDecodeError as exc:
                raise HTTPException(status_code=422, detail=f"Multi-arm JSON parameter is invalid: {exc.msg}.") from exc
            if expected_arm_allocation is not None and not isinstance(allocation_map, dict):
                raise HTTPException(status_code=422, detail="expected_arm_allocation must be a JSON object mapping each arm label to its planned proportion.")
            if missing_conversion_rates is not None and not isinstance(missing_rates_map, dict):
                raise HTTPException(status_code=422, detail="missing_conversion_rates must be a JSON object mapping each arm label to a probability between 0 and 1.")
            report = audit_multi_arm_experiment(
                frame,
                control_arm=control_arm.strip(),
                alpha=alpha,
                expected_arm_allocation=allocation_map,
                allocation_design=allocation_design,
            )
            if randomization_inference:
                report["multi_arm_analysis"]["randomization_inference"] = run_multi_arm_randomization_test(
                    frame,
                    allocation_design=allocation_design,
                    method=randomization_method,
                    n_resamples=randomization_resamples,
                    seed=randomization_seed,
                    max_exact_assignments=randomization_max_exact_assignments,
                    alpha=alpha,
                )
                # JSON numbers above 2**53-1 lose integer precision in browsers.
                randomization = report["multi_arm_analysis"]["randomization_inference"]
                if randomization["assignment_space_size"] > 2**53 - 1:
                    from decimal import Decimal
                    space = randomization["assignment_space_size"]
                    randomization["assignment_space_decimal"] = str(Decimal(space))
                    if space > float.fromhex("0x1.fffffffffffffp+1023"):
                        randomization["assignment_space_size"] = randomization["assignment_space_decimal"]
            if missing_rates_map is not None:
                report["multi_arm_analysis"]["sensitivity_analysis"] = run_multi_arm_mnar_sensitivity(
                    frame,
                    control_arm=control_arm.strip(),
                    missing_conversion_rates=missing_rates_map,
                )
                if allocation_design in {"stratified_independent", "blocked_fixed_size"}:
                    report["multi_arm_analysis"]["sensitivity_analysis"]["design_note"] = (
                        "MNAR sensitivity is a pooled arm-level scenario calculation. It is not a stratum-standardized estimate, p-value, or confidence interval."
                    )
        else:
            if randomization_inference:
                raise HTTPException(status_code=422, detail="Design-preserving randomization inference is available only for multi-arm assigned_arm CSV data.")
            if control_arm is not None or expected_arm_allocation is not None or missing_conversion_rates is not None:
                raise HTTPException(status_code=422, detail="Multi-arm query parameters require an assigned_arm CSV.")
            report = audit_experiment(
                frame,
                expected_allocation_ratio=expected_allocation_ratio,
                alpha=alpha,
                allocation_design=allocation_design,
                expected_allocation_by_stratum=allocation_by_stratum,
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
            if allocation_design in {"stratified_independent", "blocked_fixed_size"}:
                report["sensitivity_analysis"]["design_note"] = (
                    "MNAR sensitivity is a pooled arm-level scenario calculation. It is not a stratum-standardized estimate, p-value, or confidence interval."
                )
    except (ValueError, TypeError, ZeroDivisionError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    analysis_configuration = {
        "alpha": float(alpha),
        "allocation_design": allocation_design,
        "strata_column": "stratum",
        "expected_allocation_ratio": (
            float(expected_allocation_ratio) if schema_mode == "binary" else None
        ),
        "expected_allocation_by_stratum_json": expected_allocation_by_stratum,
        "control_arm": control_arm,
        "expected_arm_allocation_json": expected_arm_allocation,
        "missing_conversion_rates_json": missing_conversion_rates,
        "randomization_inference": randomization_inference,
        "randomization_method": randomization_method if randomization_inference else None,
        "randomization_resamples": randomization_resamples if randomization_inference else None,
        "randomization_seed": randomization_seed if randomization_inference else None,
        "randomization_max_exact_assignments": randomization_max_exact_assignments if randomization_inference else None,
        "control_missing_conversion_rate": control_missing_conversion_rate,
        "treatment_missing_conversion_rate": treatment_missing_conversion_rate,
    }
    report.update({
        "file_name": filename,
        "rows_received": int(len(frame)),
        "columns_received": list(frame.columns),
        "missing_outcomes": int(frame["converted"].isna().sum()),
        "participant_unit_audit": build_participant_unit_audit(frame),
        "second_opinion": build_independent_second_opinion(report, allocation_design),
        "reproducibility_manifest": build_reproducibility_manifest(
            raw, filename, frame, schema_mode, analysis_configuration,
            application_version=APP_VERSION,
        ),
        "privacy": "This API does not persist uploaded datasets. Temporary upload files may be used during parsing. Participant identifiers are never returned in audit evidence.",
    })
    return JSONResponse(content=_json_safe(report))
