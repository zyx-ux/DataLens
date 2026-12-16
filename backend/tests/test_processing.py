"""Synthetic CSV observations, including values beyond the exact float range."""

import hashlib
import json
import sqlite3
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.csv_analysis import DatasetError, describe_columns, parse_csv
from app.main import create_app
from app.processing import run
from app.quality import quality_report

RAW = b"\xef\xbb\xbfsite,time,x\r\n A ,2026-01-01,1\r\nA,2026-01-01,1\r\nB,2026-01-03,2\r\nB,2026-01-04,\r\nC,2026-01-05,8\r\n"


def transform(step, raw=RAW):
    data = parse_csv(raw)
    result, changes = run(data, [step], 500_000, 10_485_760)
    assert parse_csv(result).rows == data.rows
    assert changes[0]["after"]["rows"] == len(data.rows)
    return data


@pytest.mark.parametrize("method,expected", [
    ("constant", "NA"), ("mean", "3.0"), ("median", "1.5"), ("mode", "1"),
])
def test_fill(method, expected):
    data = transform(dict(op="missing", field="x", method=method, value="NA"))
    assert data.rows[3][-1] == expected
    assert data.rows[0][0] == " A "


@pytest.mark.parametrize("step,expected", [
    (dict(op="missing", field="x", method="delete"), ["1", "1", "2", "8"]),
    (dict(op="deduplicate", fields=[]), ["1", "2", "", "8"]),
    (dict(op="deduplicate", fields=["site"]), ["1", "2", "8"]),
    (dict(op="filter", field="site", kind="category", comparison="eq", value="B"), ["2", ""]),
    (dict(op="filter", field="x", kind="number", comparison="gt", value="1"), ["2", "8"]),
    (dict(op="filter", field="time", kind="time", comparison="ge", value="2026-01-04T08:00:00+08:00"), ["", "8"]),
])
def test_select(step, expected):
    assert [row[-1] for row in transform(step).rows] == expected


@pytest.mark.parametrize("method", ["iqr", "zscore"])
def test_outliers(method):
    base = dict(op="outliers", field="x", method=method, threshold=1)
    marked = transform(dict(base, action="mark"))
    assert marked.columns[-1] == "x_outlier"
    assert [row[-1] for row in marked.rows] == ["false", "false", "false", "", "true"]
    assert len(transform(dict(base, action="delete")).rows) == 4
    clipped = float(transform(dict(base, action="clip")).rows[-1][-1])
    assert clipped == pytest.approx(6 if method == "iqr" else 3 + (8.5 ** .5))


def test_schema_and_casting():
    assert transform(dict(op="move", field="x", position=1)).rows[0] == ["1", " A ", "2026-01-01"]
    assert transform(dict(op="rename", field="site", name="站点")).columns[0] == "站点"
    assert transform(dict(op="drop", field="time")).columns == ["site", "x"]
    assert transform(dict(op="convert", field="time", target="datetime")).rows[0][1].endswith("+00:00")
    assert transform(dict(op="convert", field="x", target="boolean"), b"x\n1\n0\n").rows == [["true"], ["false"]]
    assert transform(dict(op="convert", field="x", target="integer"), b"x\n1.0\n").rows == [["1"]]


@pytest.mark.parametrize("raw,step", [
    (b"x\n1.2", dict(op="convert", target="integer")),
    (b'x\n""', dict(op="missing", method="median")),
    (b"x\nbad", dict(op="convert", target="datetime")),
    (b"x\n1", dict(op="drop")),
    (b"x\n1", dict(op="filter", kind="number", comparison="lt", value="1")),
    (b"x\n1", dict(op="rename", name=" ")),
    (b"x\n18446744073709551617", dict(op="convert", target="number")),
])
def test_invalid_operation_aborts(raw, step):
    with pytest.raises(DatasetError, match="第 1 步"):
        transform(dict(step, field="x"), raw)


@pytest.mark.parametrize("a,b", [
    ("18446744073709551616", "18446744073709551617"),
    ("9007199254740992", "9007199254740993"), ("0.1234567890123456781", "0.1234567890123456782"),
])
def test_precision_fallback_keeps_distinct_text(a, b):
    raw = f"x\n{a}\n{b}".encode()
    data = parse_csv(raw)
    column = describe_columns(data)[0]
    assert column.numeric is None and column.unique == 2
    assert not quality_report(data).fields[0].constant
    assert transform(dict(op="filter", field="x", kind="number", comparison="gt", value=a), raw).rows == [[b]]


def upload(client, raw=RAW):
    result = client.post("/api/datasets?filename=source.csv", content=raw, headers={"Content-Type": "text/csv"})
    assert result.status_code == 201
    return "/api/datasets/" + result.json()["id"]


def save(client, base, steps):
    preview = client.post(base + "/preview", json={"steps": steps})
    assert preview.status_code == 200, preview.text
    body = dict(steps=steps, preview_hash=preview.json()["preview_hash"], filename="result.csv")
    result = client.post(base + "/versions", json=body)
    assert result.status_code == 201, result.text
    return "/api/datasets/" + result.json()["id"]


def test_version_chain_restart_and_checksum(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        base = upload(client)
        steps = [dict(op="convert", field="x", target="text")]
        preview = client.post(base + "/preview", json=dict(steps=steps)).json()
        assert preview["before"]["rows"] == preview["after"]["rows"]
        assert client.get(base + "/versions").json() == []
        assert len(list((tmp_path / "uploads").iterdir())) == 1
        changed = dict(steps=[dict(op="drop", field="time")], filename="new.csv", preview_hash=preview["preview_hash"])
        assert client.post(base + "/versions", json=changed).status_code == 409
        child = save(client, base, steps)
        leaf = save(client, child, [dict(op="deduplicate", fields=["site"])])
    with TestClient(create_app(tmp_path)) as client:
        assert client.get(base + "/csv").content == RAW
        assert client.get(leaf).json()["columns"][2]["type"] == "text"
        assert client.get(leaf + "/quality").json()["fields"][2]["type"] == "text"
        history = client.get(leaf + "/versions").json()
        assert len(history) == 2 and history[1]["changes"][0]["step"] == steps[0]
        assert history[0]["changes"][0]["affected"] == 2
        assert child.endswith(history[0]["parent_id"]) and base.endswith(history[0]["source_id"])
        assert history[1]["input_sha256"] == hashlib.sha256(RAW).hexdigest()
        assert history[0]["input_sha256"] == history[1]["output_sha256"]
        assert history[0]["output_sha256"] == hashlib.sha256(client.get(leaf + "/csv").content).hexdigest()
        (tmp_path / "uploads" / (history[0]["id"] + ".csv")).write_bytes(b"changed")
        assert client.get(leaf + "/csv").status_code == 409


def test_version_insert_failure_rolls_back(tmp_path):
    with TestClient(create_app(tmp_path), raise_server_exceptions=False) as client:
        base = upload(client)
        with sqlite3.connect(tmp_path / "datasets.sqlite3") as db:
            db.execute("CREATE TRIGGER fail BEFORE INSERT ON versions BEGIN SELECT RAISE(ABORT, 'test'); END")
        body = dict(steps=[dict(op="drop", field="x")])
        preview = client.post(base + "/preview", json=body).json()
        body.update(filename="result.csv", preview_hash=preview["preview_hash"])
        assert client.post(base + "/versions", json=body).status_code == 500
        assert len(client.get("/api/datasets").json()) == 2
        assert len(list((tmp_path / "uploads").iterdir())) == 1


@pytest.mark.parametrize("method,expected", [
    ("forward", ["", "2", "2", "2", "8", "8"]),
    ("backward", ["2", "2", "8", "8", "8", ""]),
    ("linear", ["", "2", "4.0", "6.0", "8", ""]),
])
def test_ordered_fill_leaves_unbounded_ends(method, expected):
    data = transform(dict(op="missing", field="x", method=method), b'x\n""\n2\n""\n""\n8\n""')
    assert [row[0] for row in data.rows] == expected


@pytest.mark.parametrize("method,expected", [
    ("zscore", ["-1.0", "", "1.0"]), ("minmax", ["0.0", "", "1.0"]),
])
def test_scale_uses_valid_population(method, expected):
    step = dict(op="scale", method=method, field="x")
    assert [row[0] for row in transform(step, b'x\n1\n""\n3').rows] == expected
    with pytest.raises(DatasetError, match="常量"):
        transform(step, b"x\n0.1\n0.1")


def test_encoding_order_missing_collisions_and_limits():
    raw = b'x\nA\nB\n""'
    params = dict(op="encode", field="x", order=["B", "A"])
    ordinal = transform(dict(params, method="ordinal"), raw)
    assert ordinal.rows == [["1"], ["0"], [""]]
    step = dict(params, method="onehot")
    hot = transform(step, raw)
    assert hot.columns == ["x=B", "x=A"] and hot.rows == [["0", "1"], ["1", "0"], ["", ""]]
    with pytest.raises(DatasetError, match="唯一"):
        transform(step, b"x,x=A\nA,1\nB,2")
    with pytest.raises(DatasetError, match="顺序"):
        transform(dict(step, order=["A", "A"]), raw)
    with pytest.raises(DatasetError, match="上限"):
        run(parse_csv(raw), [step], 4, 1024)


def test_recipe_restart_replay_and_parameter_changes(tmp_path):
    steps = [dict(op="rename", field="x", name="n"), dict(op="missing", field="n", method="constant", value="9")]
    recipe = dict(name="清洗", steps=steps)
    with TestClient(create_app(tmp_path)) as client:
        assert client.post("/api/recipes", json=recipe).status_code == 201
        assert client.post("/api/recipes", json=recipe).status_code == 409
    with TestClient(create_app(tmp_path)) as client:
        base = upload(client)
        stored = client.get("/api/recipes").json()[0]
        assert stored == recipe
        preview = client.post(base + "/preview", json=dict(steps=stored["steps"])).json()
        assert preview["after"]["rows"][3][2] == "9"
        assert client.post(base + "/preview", json=dict(steps=steps[:1])).json()["after"]["rows"][3][2] == ""
        steps[1]["value"] = "7"
        child = save(client, base, steps)
        assert client.get(child + "/rows").json()["rows"][3][2] == "7"
        assert client.get(base + "/csv").content == RAW
        assert client.post(base + "/preview", json=dict(steps=steps[1:])).status_code == 422


@pytest.mark.parametrize("steps", [
    [dict(op="deduplicate", fields=[]), dict(op="missing", field="x", method="linear"),
     dict(op="scale", field="x", method="zscore"), dict(op="encode", method="onehot", field="site")],
    [dict(op="outliers", field="x", method="iqr", threshold=1.5, action="clip"),
     dict(op="missing", field="x", method="median"), dict(op="convert", field="time", target="datetime"),
     dict(op="filter", field="x", kind="number", comparison="ge", value="1")],
    [dict(op="missing", field="x", method="constant", value="'); raise RuntimeError() #\n汉字"),
     dict(op="rename", field="x", name='x"\\\n#'), dict(op="move", field="time", position=1)],
])
def test_downloaded_script_matches_csv_in_separate_process(tmp_path, steps):
    with TestClient(create_app(tmp_path)) as client:
        base = upload(client)
        preview = client.post(base + "/preview", json=dict(steps=steps)).json()
        child = save(client, base, steps)
        (tmp_path / "process.py").write_text(preview["script"], encoding="utf-8")
        (tmp_path / "input.csv").write_bytes(RAW)
        cmd = [sys.executable, "-I", "process.py", "input.csv", "output.csv"]
        subprocess.run(cmd, cwd=tmp_path, check=True, capture_output=True)
        assert (tmp_path / "output.csv").read_bytes() == client.get(child + "/csv").content
        assert subprocess.run(cmd, cwd=tmp_path, capture_output=True).returncode != 0
        assert (tmp_path / "input.csv").read_bytes() == RAW


@pytest.mark.parametrize("encoding,displayed_value", [
    ("utf-8", "汉字"),
    ("cp1252", r"\u6c49\u5b57"),
    ("gbk", "汉字"),
])
def test_downloaded_script_respects_stdout_encoding(tmp_path, encoding, displayed_value):
    raw = b"value,reading\r\n,1.2345678901234567\r\nok,18446744073709551617\r\n"
    steps = [dict(op="missing", field="value", method="constant", value="汉字")]
    with TestClient(create_app(tmp_path / "data")) as client:
        base = upload(client, raw)
        preview = client.post(base + "/preview", json=dict(steps=steps)).json()
        child = save(client, base, steps)
        exported = client.get(child + "/csv").content

    (tmp_path / "process.py").write_text(preview["script"], encoding="utf-8")
    (tmp_path / "input.csv").write_bytes(raw)
    # Configure only the child stream so the test is independent of the host locale.
    launcher = (
        "import runpy, sys\n"
        "sys.stdout.reconfigure(encoding=sys.argv[1], errors='strict')\n"
        "sys.argv = sys.argv[2:]\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n"
    )
    command = [sys.executable, "-I", "-c", launcher, encoding, "process.py", "input.csv", "output.csv"]
    result = subprocess.run(command, cwd=tmp_path, capture_output=True)
    assert result.returncode == 0, result.stderr.decode("ascii", errors="backslashreplace")
    assert displayed_value in result.stdout.decode(encoding)
    assert b"SHA-256 " + hashlib.sha256(exported).hexdigest().encode("ascii") in result.stdout
    assert (tmp_path / "output.csv").read_bytes() == exported
    assert exported == "value,reading\r\n汉字,1.2345678901234567\r\nok,18446744073709551617\r\n".encode("utf-8")
    assert (tmp_path / "input.csv").read_bytes() == raw


def test_old_database_recalculates_unreliable_numeric_snapshot(tmp_path):
    raw = b"id\n18446744073709551616\n18446744073709551617\n"
    with TestClient(create_app(tmp_path)) as client:
        base = upload(client, raw)
        summary = client.get(base).json()
        for key in ("sha256", "types", "source_id", "parent_id"):
            del summary[key]
        summary["columns"][0].update(type="integer", unique=1)
    with sqlite3.connect(tmp_path / "datasets.sqlite3") as db:
        db.execute("UPDATE datasets SET summary = ?", (json.dumps(summary),))
        db.execute("DROP TABLE versions")
        db.execute("DROP TABLE recipes")
    with TestClient(create_app(tmp_path)) as client:
        column = client.get(base).json()["columns"][0]
        assert column["type"] == "text" and column["unique"] == 2
        assert client.get(base + "/quality").json()["constant_fields"] == 0
        child = save(client, base, [dict(op="rename", field="id", name="identifier")])
        assert client.get(child + "/rows").json()["rows"][1] == ["18446744073709551617"]
        assert client.get(base + "/csv").content == raw


def test_preview_cannot_cross_versions_and_export_retains_name(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        base = upload(client)
        other = upload(client)
        steps = [dict(op="drop", field="time")]
        fingerprint = client.post(base + "/preview", json=dict(steps=steps)).json()["preview_hash"]
        body = dict(steps=steps, preview_hash=fingerprint, filename="派生.csv")
        assert client.post(other + "/versions", json=body).status_code == 409
        child = client.post(base + "/versions", json=body).json()
        exported = client.get("/api/datasets/" + child["id"] + "/csv")
        assert "filename*=UTF-8''%E6%B4%BE%E7%94%9F.csv" in exported.headers["Content-Disposition"]


def test_reject_expansion_and_unsafe_derived_numbers():
    step = dict(op="missing", field="x", method="forward")
    with pytest.raises(DatasetError, match="字节"):
        run(parse_csv(b'x\nlonger\n""\n""\n""'), [step], 500, 16)
    with pytest.raises(DatasetError, match="精度"):
        transform(dict(step, method="mean"), b'x\n10000000000000000\n10000000000000002\n""')
    with pytest.raises(DatasetError, match="下溢"):
        transform(dict(step, method="mean"), b'x\n5e-324\n0\n0\n""')


def test_reject_invalid_steps_and_protect_sample(tmp_path):
    with TestClient(create_app(tmp_path)) as client:
        base = "/api/datasets/sample"
        original = client.get(base + "/csv").content
        drop = dict(op="drop", field="species")
        for steps in ([], [drop] * 33, [dict(drop, extra=True)], [dict(drop, op="invalid")]):
            assert client.post(base + "/preview", json=dict(steps=steps)).status_code == 422
        child = save(client, base, [drop])
        assert client.get(child).json()["column_count"] == 6
        assert client.get(base + "/csv").content == original
        assert client.get(base + "/rows").json()["rows"][0][0] == "Adelie"
