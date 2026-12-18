"""Verify DataLens upload limits, replay and persistence through Compose."""

from contextlib import closing
import hashlib
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "docs" / "examples" / "quality_example.csv"
BASE_URL = "http://127.0.0.1:8080"
UPLOAD_LIMIT = 200 * 2**20
EXPECTED_DERIVED_HASH = "9d269a5bcd4b9ef68b21ac525c6c18fa51fb1f913eabff7b00124fe01213477c"
STEPS = [
    {"op": "missing", "field": "value", "method": "median"},
    {"op": "deduplicate", "fields": []},
]


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def check_upload_boundary(read_json):
    columns = 500
    header = (",".join(f"f{i}" for i in range(columns)) + "\n").encode()
    line = b",".join([b"z" * 99] * columns) + b"\n"
    full_rows, remainder = divmod(UPLOAD_LIMIT - len(header), len(line))
    width, extra = divmod(remainder - columns, columns)
    last_row = ["y" * (width + (index < extra)) for index in range(columns)]
    rows = full_rows + 1
    path = "/api/datasets?filename=upload-boundary.csv"

    with TemporaryDirectory(prefix="datalens-upload-boundary-") as directory:
        sample = Path(directory) / "boundary.csv"
        with sample.open("wb") as stream:
            stream.write(header)
            for _ in range(full_rows):
                stream.write(line)
            stream.write((",".join(last_row) + "\n").encode())
        require(sample.stat().st_size == UPLOAD_LIMIT, "Fixture is not exactly 200 MiB")
        with sample.open("rb") as stream:
            expected_hash = hashlib.file_digest(stream, "sha256").hexdigest()
            stream.seek(0)
            start = perf_counter()
            with closing(HTTPConnection("127.0.0.1", 8080, timeout=600)) as connection:
                connection.request("POST", path, stream, {
                    "Content-Type": "text/csv", "Content-Length": str(UPLOAD_LIMIT),
                })
                with connection.getresponse() as response:
                    require(response.status == 201, f"Upload boundary returned HTTP {response.status}")
                    summary = json.load(response)

    require(summary["size_bytes"] == UPLOAD_LIMIT and summary["sha256"] == expected_hash,
            "Proxied upload changed the byte count or SHA-256")
    require(summary["row_count"] == rows and summary["column_count"] == columns and summary["missing_cells"] == 0,
            "Unexpected dimensions or missing count for the boundary CSV")
    page = read_json(f"/api/datasets/{summary['id']}/rows?page={rows}&page_size=1")
    require(page["total"] == rows and page["rows"] == [last_row], "Incorrect last page for the boundary CSV")
    print(f"Nginx accepted {UPLOAD_LIMIT} bytes: HTTP 201, {rows} rows x {columns} columns, "
          f"last page verified, SHA-256={expected_hash}, {perf_counter() - start:.3f} s", flush=True)

    # Send headers only. Nginx must reject them before requesting the body.
    with closing(HTTPConnection("127.0.0.1", 8080, timeout=15)) as connection:
        connection.request("POST", path, headers={
            "Content-Type": "text/csv", "Content-Length": str(UPLOAD_LIMIT + 1), "Expect": "100-continue",
        })
        with connection.getresponse() as response:
            body = response.read()
            require(response.status == 413 and response.getheader("Content-Type", "").startswith("text/html")
                    and b"nginx" in body.lower(), f"Expected Nginx HTTP 413, received HTTP {response.status}")
    print(f"Nginx rejected {UPLOAD_LIMIT + 1} declared bytes: HTTP 413 before upload", flush=True)


def main():
    project = f"datalens-persistence-{uuid4().hex[:12]}"
    volume = f"{project}_datalens-data"
    http = build_opener(ProxyHandler({}))

    def request(path, data=None, media_type="application/json"):
        headers = {"Content-Type": media_type} if data is not None else {}
        with http.open(Request(BASE_URL + path, data=data, headers=headers), timeout=15) as response:
            return response.read()

    def read_json(path, payload=None):
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        return json.loads(request(path, body))

    def compose(*args, capture=False, check=True, stdin=None):
        return subprocess.run(
            ["docker", "compose", "--project-name", project, *args],
            cwd=ROOT, text=True, input=stdin, stdout=subprocess.PIPE if capture else None, check=check,
        ).stdout

    def check_health():
        require(b"<title>DataLens" in request("/"), "DataLens page unavailable")
        require(read_json("/api/health") == {"status": "ok"}, "DataLens API unhealthy")

    sample = SAMPLE.read_bytes()
    print(f"Isolated Compose project: {project}", flush=True)
    try:
        compose("up", "--build", "--wait", "--wait-timeout", "90")
        check_health()
        first_containers = set(compose("ps", "--all", "--quiet", capture=True).split())
        require(len(first_containers) == 2, "Expected two running service containers")
        source = json.loads(request("/api/datasets?filename=quality_example.csv", sample, "text/csv"))
        require(source["row_count"] == 8 and source["missing_cells"] == 1, "Unexpected source counts")
        source_path = f"/api/datasets/{source['id']}"
        preview = read_json(source_path + "/preview", {"steps": STEPS})
        require(len(preview["before"]["rows"]) == 8 and len(preview["after"]["rows"]) == 7,
                "Unexpected preview row counts")
        derived = read_json(source_path + "/versions", {
            "steps": STEPS, "filename": "quality_processed.csv", "preview_hash": preview["preview_hash"],
        })
        require(derived["row_count"] == 7 and derived["missing_cells"] == 0, "Unexpected derived counts")
        derived_path = f"/api/datasets/{derived['id']}"
        original_bytes = request(source_path + "/csv")
        derived_bytes = request(derived_path + "/csv")
        original_hash = digest(original_bytes)
        derived_hash = digest(derived_bytes)
        require(original_bytes == sample and source["sha256"] == original_hash, "Original bytes changed")
        require(derived_hash == derived["sha256"] == EXPECTED_DERIVED_HASH, "Unexpected derived export digest")
        history = read_json(derived_path + "/versions")
        require(len(history) == 1, "Expected one processing history record")
        record = history[0]
        require(record["id"] == derived["id"] and record["source_id"] == record["parent_id"] == source["id"],
                "Incorrect processing ancestry")
        require(record["changes"] == preview["changes"], "Incorrect processing steps or counts")
        require(record["input_sha256"] == original_hash and record["output_sha256"] == derived_hash,
                "Incorrect history digests")
        print(f"Before restart SHA-256 original={original_hash} derived={derived_hash}", flush=True)

        compose("down")
        require(not compose("ps", "--all", "--quiet", capture=True).split(), "Containers survived teardown")
        subprocess.run(["docker", "volume", "inspect", "--format", "{{.Name}}", volume], check=True)
        compose("up", "--no-build", "--wait", "--wait-timeout", "90")
        check_health()
        restarted = set(compose("ps", "--all", "--quiet", capture=True).split())
        require(len(restarted) == 2 and restarted.isdisjoint(first_containers), "Containers were not recreated")

        require(read_json(source_path) == source and read_json(derived_path) == derived,
                "Dataset metadata changed or disappeared after restart")
        require(read_json(source_path + "/versions") == read_json(derived_path + "/versions") == history,
                "Processing history changed or disappeared after restart")
        restarted_source = request(source_path + "/csv")
        restarted_derived = request(derived_path + "/csv")
        require(restarted_source == original_bytes and restarted_derived == derived_bytes,
                "CSV contents changed after restart")
        print(f"After restart SHA-256 original={digest(restarted_source)} derived={digest(restarted_derived)}",
              flush=True)
        print("Verified dataset metadata, processing history and both CSV files after container recreation.",
              flush=True)
        replay_hash = compose("exec", "-T", "backend", "python", "-c", """
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

script, source = json.load(sys.stdin)
with TemporaryDirectory() as directory:
    root = Path(directory)
    (root / 'process.py').write_text(script, encoding='utf-8')
    (root / 'input.csv').write_bytes(bytes.fromhex(source))
    subprocess.run([sys.executable, '-I', 'process.py', 'input.csv', 'output.csv'],
                   cwd=root, stdout=sys.stderr, check=True)
    print(hashlib.sha256((root / 'output.csv').read_bytes()).hexdigest())
""", capture=True, stdin=json.dumps([preview["script"], restarted_source.hex()])).strip()
        require(replay_hash == derived_hash, "Standalone replay does not match the persisted derived CSV")
        print(f"Standalone Python replay SHA-256={replay_hash}", flush=True)
        check_upload_boundary(read_json)
    except Exception:
        compose("logs", "--no-color", "--tail", "80", check=False)
        raise
    finally:
        compose("down", "--volumes")


if __name__ == "__main__":
    main()
