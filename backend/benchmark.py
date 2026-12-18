"""Measure one synthetic dataset per fresh process using the loopback HTTP API."""

import argparse
import csv
import ctypes
import json
import os
import socket
import subprocess
import sys
import tempfile
from hashlib import file_digest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from time import perf_counter, sleep

import uvicorn

from app.main import create_app


def working_set():
    if sys.platform != "win32":
        import resource
        divisor = 2**20 if sys.platform == "darwin" else 1024
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / divisor

    class Counters(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("faults", ctypes.c_uint32),
                    ("peak", ctypes.c_size_t), ("current", ctypes.c_size_t),
                    ("remaining", ctypes.c_size_t * 6)]

    info = Counters()
    if not ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(info), ctypes.sizeof(info)):
        raise ctypes.WinError()
    return info.peak / 2**20


def synthetic(path, rows, columns):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["id", "group", "time", *(f"x{i}" for i in range(columns - 3))])
        for i in range(rows):
            writer.writerow([i, f"G{i % 20}", f"2026-01-{i % 27 + 1:02d}",
                             "" if i % 10 == 0 else i % 100,
                             *((i + j) % 100 for j in range(1, columns - 3))])


def digest(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def benchmark(directory, rows, columns, enable_max_work):
    source = directory / "synthetic.csv"
    synthetic(source, rows, columns)
    size = source.stat().st_size
    source_hash = digest(source)
    print(f"{rows} x {columns}: {size} bytes, SHA-256 {source_hash}", flush=True)
    settings = {name: value for name, value in os.environ.items() if not name.startswith("DATALENS_MAX_")}
    if enable_max_work:
        settings.update(DATALENS_MAX_WORK_CELLS="20000000", DATALENS_MAX_WORK_BYTES=str(200 * 2**20))
    # A fresh loopback server keeps client and fixture generation outside server peak memory.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    log = directory / "server.log"
    with log.open("w", encoding="utf-8") as output:
        server = subprocess.Popen([sys.executable, __file__, "--serve", str(directory / "data"), "--port", str(port)],
                                  stdout=output, stderr=subprocess.STDOUT, env=settings)
    def request(label, path, payload=None, *, status=200, file=None, target=None):
        start = perf_counter()
        headers = {}
        if file:
            payload = file
            headers = {"Content-Type": "text/csv", "Content-Length": str(size)}
        elif payload is not None:
            payload = json.dumps(payload)
            headers = {"Content-Type": "application/json"}
        with closing(HTTPConnection("127.0.0.1", port, timeout=600)) as connection:
            connection.request("GET" if payload is None else "POST", path, payload, headers)
            with connection.getresponse() as response:
                if response.status != status:
                    raise AssertionError((label, response.status, response.read(1000)))
                if target:
                    with target.open("wb") as stream:
                        while block := response.read(2**20):
                            stream.write(block)
                    result = None
                else:
                    result = json.load(response)
        print(f"{label}: HTTP {status}, {perf_counter() - start:.3f} s", flush=True)
        return result

    def peak(label):
        memory = request(label, "/benchmark-memory")
        print(f"{label} peak working set: {memory['peak_mib']:.1f} MiB", flush=True)

    try:
        for _ in range(100):
            if server.poll() is not None:
                raise RuntimeError("Capacity test server failed to start")
            try:
                request("health", "/api/health")
                break
            except OSError:
                sleep(0.1)
        else:
            raise TimeoutError("Capacity test server did not start")
        with source.open("rb") as stream:
            original = request("upload and summary", "/api/datasets?filename=synthetic.csv", file=stream, status=201)
        assert (original["row_count"], original["column_count"], original["missing_cells"]) == (rows, columns, rows // 10)
        assert original["sha256"] == source_hash
        assert original["columns"][0]["numeric"]["mean"] == (rows - 1) / 2
        base = "/api/datasets/" + original["id"]
        page = request("last row", f"{base}/rows?page={rows}&page_size=1")
        assert page["total"] == rows and page["rows"][0][0] == str(rows - 1)
        report = request("quality overview", base + "/quality")
        assert report["missing_cells"] == rows // 10 and report["duplicate_rows"] == 0
        duplicates = request("selected duplicate groups", base + "/quality/duplicates", {"fields": ["group"]})
        assert duplicates["group_count"] == 20 and duplicates["duplicate_rows"] == rows
        outliers = request("outliers", base + "/quality/outliers", {"field": "id"})
        assert outliers["count"] == rows and outliers["outlier_count"] == 0
        time = request("time continuity", base + "/quality/time", {"field": "time", "group_field": "group"})
        assert time["group_count"] == 20 and time["totals"]["valid_count"] == rows
        peak("Import and quality")

        steps = [{"op": "missing", "field": "x0", "method": "median"},
                 {"op": "filter", "field": "id", "kind": "number", "comparison": "lt", "value": str(rows - 1)}]
        if not enable_max_work and rows * columns > 10_000_000:
            result = request("default preprocessing guard", base + "/preview", {"steps": steps}, status=413)
            assert result["code"] == "processing_budget_exceeded"
        else:
            preview = request("preview", base + "/preview", {"steps": steps})
            assert preview["changes"][-1]["after"] == {"rows": rows - 1, "columns": columns, "missing": 0}
            derived = request("save", base + "/versions", {
                "steps": steps, "filename": "derived.csv", "preview_hash": preview["preview_hash"],
            }, status=201)
            derived_path = "/api/datasets/" + derived["id"]
            history = request("history", derived_path + "/versions")
            assert history[0]["parent_id"] == original["id"]
            exported = directory / "export.csv"
            request("export derived", derived_path + "/csv", target=exported)
            assert digest(exported) == history[0]["output_sha256"] == derived["sha256"]
            script = directory / "process.py"
            script.write_text(preview["script"], encoding="utf-8")
            start = perf_counter()
            replay = directory / "replay.csv"
            subprocess.run([sys.executable, "-I", script, source, replay], check=True, capture_output=True)
            assert digest(replay) == digest(exported)
            print(f"independent replay: {perf_counter() - start:.3f} s, derived SHA-256 {digest(exported)}", flush=True)
        exported_original = directory / "original.csv"
        request("export original", base + "/csv", target=exported_original)
        assert digest(exported_original) == source_hash
        peak("Server")
    except BaseException:
        print(log.read_text(encoding="utf-8", errors="replace")[-9000:], flush=True)
        raise
    finally:
        server.terminate()
        server.wait()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, default=420_000)
    parser.add_argument("--columns", type=int, default=19)
    parser.add_argument("--max-work", action="store_true", help="opt in to the maximum preprocessing limits")
    parser.add_argument("--serve", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--port", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.serve:
        app = create_app(args.serve)

        @app.get("/benchmark-memory")
        def memory():
            peak = working_set()
            print(f"Server peak working set: {peak:.1f} MiB", flush=True)
            return {"peak_mib": peak}

        uvicorn.run(app, host="127.0.0.1", port=args.port, log_level="warning")
    else:
        with tempfile.TemporaryDirectory(prefix="datalens-capacity-") as tmp:
            benchmark(Path(tmp), args.rows, args.columns, args.max_work)
