"""Fixed, inspectable teaching cases. No uploaded files are used."""
import os
from functools import lru_cache
from pathlib import Path

import pandas as pd
from fastapi import APIRouter, HTTPException, Response

from src.evaluation.analyze_hillstrom_multi_arm import prepare_hillstrom_upload_frame

router = APIRouter()
HILLSTROM = Path(__file__).resolve().parents[2] / "data/raw/hillstrom.csv"


def hillstrom_available():
    return os.getenv("ENABLE_HILLSTROM", "0") == "1" and HILLSTROM.is_file()


@lru_cache(maxsize=1)
def hillstrom():
    source = pd.read_csv(HILLSTROM, usecols=["segment", "conversion"])
    return prepare_hillstrom_upload_frame(source).to_csv(index=False)


@router.get("/api/examples/{name}", response_class=Response)
def example(name: str):
    if name == "hillstrom":
        if not hillstrom_available():
            raise HTTPException(404, "Hillstrom example is unavailable.")
        csv_text = hillstrom()
    elif name in {"multi", "rare"}:
        # Every cell contains 100 assignments. Counts are illustrative.
        counts = [[10, 16, 13], [22, 27, 18]] if name == "multi" else [[0, 1, 0], [0, 3, 2]]
        rows = [(arm, arm, group, int(i < events))
                for group, local in zip(["North", "South"], counts)
                for arm, events in zip(["Control", "A", "B"], local)
                for i in range(100)]
        csv_text = pd.DataFrame(rows, columns=[
            "assigned_arm", "exposed_arm", "stratum", "converted"
        ]).to_csv(index=False)
    elif name in {"healthy", "allocation", "missing", "exposure"}:
        sizes = (50, 150) if name == "allocation" else (100, 100)
        rows = []
        for arm, size in enumerate(sizes):
            for i in range(size):
                exposed = 1-arm if name == "exposure" and i < 15 else arm
                result = int(i >= size - size*(10 + 5*arm)//100)
                if name == "missing" and arm and i < 40:
                    result = None
                rows.append((arm, exposed, result))
        csv_text = pd.DataFrame(rows, columns=[
            "assigned_treatment", "exposed_treatment", "converted"
        ]).to_csv(index=False)
    else:
        raise HTTPException(404, "Unknown example.")
    return Response(csv_text, media_type="text/csv")
