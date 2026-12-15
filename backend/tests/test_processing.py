"""Synthetic CSV observations, including values beyond the exact float range."""

import hashlib
import sqlite3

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
