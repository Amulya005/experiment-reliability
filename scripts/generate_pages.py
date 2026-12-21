"""Generate only the six simulated public reports via the real FastAPI routes."""
import hashlib
import json
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app.main import app

OUTPUT = Path(__file__).resolve().parents[1] / "frontend" / "pages-data"
BINARY = dict(alpha=0.05, expected_allocation_ratio=0.5, allocation_design="independent")
BLOCKED = dict(
    alpha=0.05, control_arm="Control", allocation_design="blocked_fixed_size",
    expected_arm_allocation=json.dumps(dict.fromkeys(("Control", "A", "B"), 1 / 3)),
)
CASES = {
    "healthy": BINARY,
    "allocation": BINARY,
    "exposure": BINARY,
    "missing": dict(BINARY, control_missing_conversion_rate=0.10,
                    treatment_missing_conversion_rate=0.15),
    "multi": BLOCKED,
    "rare": dict(BLOCKED, randomization_inference=True,
                 randomization_method="auto", randomization_resamples=999),
}


def generate(output=OUTPUT):
    output.mkdir(parents=True, exist_ok=True)
    with TestClient(app) as client:
        for name, params in CASES.items():
            csv = client.get(f"/api/examples/{name}").raise_for_status().content
            # Canonical line endings give the same input digest on Windows and Linux.
            csv = csv.replace(b"\r\n", b"\n")
            report = client.post(
                "/api/audit", params=params,
                files={"file": (f"simulated-{name}.csv", csv, "text/csv")},
            ).raise_for_status().json()
            if report["reproducibility_manifest"]["dataset_sha256"] != hashlib.sha256(csv).hexdigest():
                raise ValueError(f"Unexpected report digest for {name}")
            data = json.dumps(report, sort_keys=True, indent=2, allow_nan=False) + "\n"
            (output / f"{name}.json").write_bytes(data.encode("utf-8"))
            print(name, report["rows_received"], report["overall_status"])


if __name__ == "__main__":
    generate()
