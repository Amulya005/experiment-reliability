"""From the repo root run python scripts/measure_api.py with psutil installed."""
import json
import os
import platform
import socket
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import httpx
import psutil


def measure(client, process, example, settings):
    response = client.get("/api/examples/" + example)
    response.raise_for_status()
    files = {"file": ("example.csv", response.content, "text/csv")}

    def audit():
        result = client.post("/api/audit", params=settings, files=files)
        return result.raise_for_status().json()

    warm = audit()
    samples = []
    memory = [process.memory_info().rss]
    stop = threading.Event()

    def observe():
        while not stop.wait(.01):
            memory.append(process.memory_info().rss)

    thread = threading.Thread(target=observe)
    thread.start()
    cpu = process.cpu_times()
    try:
        for _ in range(5):
            start = time.perf_counter()
            result = audit()
            samples.append(round(1000*(time.perf_counter()-start), 2))
            assert result["rows_received"] == warm["rows_received"]
    finally:
        stop.set()
        thread.join()
    after = process.cpu_times()
    return dict(dataset=example, rows=warm["rows_received"], settings=settings,
                bytes=len(response.content), milliseconds=samples, median_ms=statistics.median(samples),
                peak_sampled_rss_mib=round(max(memory)/2**20, 2),
                server_cpu_seconds=round(after.system+after.user-cpu.system-cpu.user, 3))


def main():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    child = subprocess.Popen(
        [sys.executable, "-c", "import os,uvicorn; print(os.getpid(),flush=True); uvicorn.main()", "backend.app.main:app", "--host", "127.0.0.1",
         "--port", str(port), "--no-access-log", "--log-level", "warning"],
        stdout=subprocess.PIPE,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
    )
    try:
        process = psutil.Process(int(child.stdout.readline()))
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=70, trust_env=False) as client:
            for _ in range(200):
                if child.poll() is not None:
                    raise RuntimeError("API failed to start")
                try:
                    readiness = client.get("/api/ready").raise_for_status().json()
                    break
                except httpx.ConnectError:
                    time.sleep(.25)
            else:
                raise RuntimeError("API did not become ready")
            blocked = dict(control_arm="Control", allocation_design="blocked_fixed_size")
            cases = [
                ("healthy", {}), ("multi", blocked),
                ("rare", dict(blocked, randomization_inference=True, randomization_resamples=999)),
            ]
            if readiness.get("hillstrom_available") is True:
                cases.append(("hillstrom", dict(control_arm="No E-Mail")))
            measurements = [measure(client, process, name, params) for name, params in cases]
        summary = dict(os=platform.system(), python=platform.python_version(),
                       logical_cpus=os.cpu_count(), measurements=measurements)
        Path("reports/production_latency.json").write_text(json.dumps(summary, indent=2)+"\n")
        for row in measurements:
            print(row)
    finally:
        if child.poll() is None:
            if process.pid != child.pid and process.is_running():
                process.terminate()
            child.terminate()
        child.wait(timeout=15)


if __name__ == "__main__":
    main()
