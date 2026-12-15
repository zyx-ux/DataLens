"""Run from backend/ on Windows. Synthetic data only, isolated local storage."""

import ctypes
import hashlib
import io
import tempfile
from pathlib import Path
from time import perf_counter

from fastapi.testclient import TestClient

from app.main import create_app


def working_set():
    # PROCESS_MEMORY_COUNTERS has two DWORDs followed by eight SIZE_T fields.
    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("peak", ctypes.c_size_t), ("current", ctypes.c_size_t),
                    ("remaining", ctypes.c_size_t * 6)]

    info = Counters()
    size = ctypes.sizeof(info)
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(info), size):
        raise ctypes.WinError()
    return f"working set {info.current / 2**20:.1f} MiB, process peak {info.peak / 2**20:.1f} MiB"


def measure(label, request, status=200):
    start = perf_counter()
    response = request()
    elapsed = perf_counter() - start
    print(f"{label}: HTTP {response.status_code}, {elapsed:.3f} s, {working_set()}", flush=True)
    assert response.status_code == status, response.text[:200]
    return response


def synthetic():
    raw = io.BytesIO()
    raw.write(("id,group," + ",".join(f"x{i}" for i in range(17)) + "\n").encode())
    for i in range(420_000):
        values = [str(i), f"G{i % 20}", "" if i % 10 == 0 else str(i % 100)]
        values.extend(str((i + j) % 100) for j in range(1, 17))
        raw.write((",".join(values) + "\n").encode())
    return raw.getvalue()


def benchmark(directory: Path):
    raw = synthetic()
    print(f"420000 x 19, {len(raw)} bytes, {working_set()}", flush=True)

    def upload():
        return client.post("/api/datasets?filename=synthetic.csv", content=raw, headers={"Content-Type": "text/csv"})

    with TestClient(create_app(directory)) as client:
        assert measure("default", upload, 413).json()["code"] == "file_too_large"
    app = create_app(directory, 48 * 2**20, max_rows=450_000, max_cells=8_500_000)
    with TestClient(app) as client:
        original = measure("upload", upload, 201).json()
        assert original["missing_cells"] == 42000
        base = "/api/datasets/" + original["id"]
        steps = [
            {"op": "missing", "field": "x0", "method": "median"},
            {"op": "filter", "field": "id", "kind": "number", "comparison": "lt", "value": "400000"},
        ]
        preview = measure("preview", lambda: client.post(base + "/preview", json=dict(steps=steps))).json()
        assert preview["changes"][-1]["after"] == dict(rows=400000, columns=19, missing=0)
        body = dict(steps=steps, filename="result.csv", preview_hash=preview["preview_hash"])
        result = measure("save", lambda: client.post(base + "/versions", json=body), 201).json()
        assert result["row_count"] == 400000 and result["missing_cells"] == 0
        saved = "/api/datasets/" + result["id"]
        csv = measure("export", lambda: client.get(saved + "/csv")).content
        assert hashlib.sha256(csv).hexdigest() == result["sha256"]
        assert client.get(base + "/csv").content == raw
        assert measure("last row", lambda: client.get(saved + "/rows?page=400000&page_size=1")).json()["rows"][0][0] == "399999"
        print(f"Verified original and saved CSV ({len(csv)} bytes).", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="datalens-capacity-") as tmp:
        benchmark(Path(tmp))
