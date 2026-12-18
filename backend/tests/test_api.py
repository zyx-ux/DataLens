import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.csv_analysis import describe_columns, parse_csv
from app.main import create_app
from app.quality import DuplicateRequest, analyze_duplicates, quality_report

CSV_HEADERS = {"content-type": "text/csv"}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, max_upload_bytes=1024)) as connection:
        yield connection


def test_health_configuration_and_sample(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    config = client.get("/api/config").json()
    assert config["max_upload_bytes"] == 1024
    assert (config["max_rows"], config["max_columns"], config["max_cells"]) == (1_000_000, 500, 20_000_000)
    assert [dataset["id"] for dataset in client.get("/api/datasets").json()] == ["sample"]
    summary = client.get("/api/datasets/sample").json()
    assert (summary["row_count"], summary["column_count"], summary["missing_cells"]) == (144, 7, 14)
    preview = client.get("/api/datasets/sample/rows?page=2&page_size=3").json()
    assert preview["page"] == 2
    assert len(preview["rows"]) == 3


def test_upload_pagination_and_persistence(client, tmp_path):
    filename = "实验.csv"
    payload = b"\xef\xbb\xbfid,score\r\n001,2.00\r\n002,4.00\r\n003,\r\n"
    response = client.post("/api/datasets", params={"filename": filename}, content=payload, headers=CSV_HEADERS)
    assert response.status_code == 201
    summary = response.json()
    dataset_id = summary["id"]
    assert (summary["filename"], summary["size_bytes"], summary["missing_cells"]) == (filename, len(payload), 1)
    assert (tmp_path / "uploads" / f"{dataset_id}.csv").read_bytes() == payload
    assert summary["columns"][1]["numeric"]["mean"] == 3
    assert client.get(f"/api/datasets/{dataset_id}/rows?page_size=2").json()["rows"] == [
        ["001", "2.00"], ["002", "4.00"]
    ]
    assert client.get(f"/api/datasets/{dataset_id}/rows?page=2&page_size=2").json()["rows"] == [["003", ""]]
    assert client.get(f"/api/datasets/{dataset_id}/rows?page=3").json()["rows"] == []
    assert client.get(f"/api/datasets/{dataset_id}/rows?page_size=101").status_code == 422

    with TestClient(create_app(tmp_path)) as reopened:
        assert reopened.get(f"/api/datasets/{dataset_id}").json() == summary
        items = reopened.get("/api/datasets").json()
        assert [item["id"] for item in items] == [dataset_id, "sample"]
        assert "columns" not in items[0]
        assert reopened.get(f"/api/datasets/{dataset_id}/rows").json()["total"] == 3


@pytest.mark.parametrize(("name", "media_type", "payload", "status", "code"), [
    ("data.xlsx", "text/csv", b"a\nx\n", 400, "invalid_filename"),
    ("data.csv", "text/plain", b"a\nx\n", 415, "unsupported_media_type"),
    ("data.csv", "text/csv", b"a,b\n1", 400, "invalid_row"),
    ("data.csv", "text/csv", b"a\n" + b"x" * 1024, 413, "file_too_large"),
])
def test_failed_uploads_leave_no_files(client, tmp_path, name, media_type, payload, status, code):
    response = client.post(
        "/api/datasets", params={"filename": name}, content=payload, headers={"content-type": media_type},
    )
    assert (response.status_code, response.json()["code"]) == (status, code)
    assert list((tmp_path / "uploads").iterdir()) == []
    assert [item["id"] for item in client.get("/api/datasets").json()] == ["sample"]


def test_streamed_upload_is_limited_without_content_length(client):
    def chunks():
        yield b"a\n" + b"x" * 600
        yield b"x" * 600

    response = client.post(
        "/api/datasets", params={"filename": "large.csv"}, content=chunks(), headers=CSV_HEADERS,
    )
    assert "content-length" not in response.request.headers
    assert (response.status_code, response.json()["code"]) == (413, "file_too_large")


def test_upload_at_exact_limit_is_accepted(client):
    payload = b"a\n" + b"x" * 1022
    response = client.post(
        "/api/datasets", params={"filename": "exact.csv"}, content=payload, headers=CSV_HEADERS,
    )
    assert response.status_code == 201


def test_missing_dataset_returns_404(client):
    response = client.get("/api/datasets/missing/rows")
    assert (response.status_code, response.json()["code"]) == (404, "dataset_not_found")


def test_capacity_config_dimension_failure_and_separate_processing_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("DATALENS_MAX_ROWS", "4")
    monkeypatch.setenv("DATALENS_MAX_COLUMNS", "2")
    monkeypatch.setenv("DATALENS_MAX_CELLS", "6")
    monkeypatch.setenv("DATALENS_MAX_WORK_CELLS", "4")
    with TestClient(create_app(tmp_path)) as client:
        config = client.get("/api/config").json()
        assert (config["max_rows"], config["max_columns"], config["max_cells"], config["max_work_cells"]) == (4, 2, 6, 4)
        for raw in (b"a,b,c\n1,2,3\n", b"a,b\n1,2\n2,3\n3,4\n4,5\n", b"id\n1\n2\n3\n4\n5\n"):
            rejected = client.post("/api/datasets?filename=test.csv", content=raw, headers=CSV_HEADERS)
            assert rejected.status_code == 413 and rejected.json()["code"] == "dataset_too_large"
        assert list((tmp_path / "uploads").iterdir()) == []
        raw = b"a,b\n1,2\n2,3\n3,4\n"
        created = client.post("/api/datasets?filename=test.csv", content=raw, headers=CSV_HEADERS)
        assert created.status_code == 201
        path = "/api/datasets/" + created.json()["id"]
        assert client.get(path + "/quality").json()["row_count"] == 3
        result = client.post(path + "/preview", json={"steps": [{"op": "drop", "field": "b"}]})
        assert result.status_code == 413 and result.json()["code"] == "processing_budget_exceeded"
        assert client.get(path + "/versions").json() == []
        assert client.get(path + "/csv").content == raw


def test_sparse_index_handles_quoted_records_blank_lines_and_legacy_read(tmp_path):
    raw = ("\ufeffid,value\r\n" + "".join(f'{i},"a\r\n汉字"\r\n\r\n' for i in range(512))
           + '"\ufeff512"," x "\r\n513,2\r\n').encode("utf-8")
    with TestClient(create_app(tmp_path)) as client:
        result = client.post("/api/datasets?filename=pages.csv", content=raw, headers=CSV_HEADERS)
        assert result.status_code == 201
        dataset_id = result.json()["id"]

    path = f"/api/datasets/{dataset_id}"
    with TestClient(create_app(tmp_path)) as client:
        assert client.get(path + "/rows?page=513&page_size=1").json()["rows"] == [["\ufeff512", " x "]]
        short = client.get(path + "/rows?page=513&page_size=1&max_cell_chars=3").json()
        assert short["rows"] == [["\ufeff51…", " x "]] and short["truncated_cells"] == 1
        with closing(sqlite3.connect(tmp_path / "datasets.sqlite3")) as db, db:
            db.execute("DELETE FROM csv_pages")
        assert client.get(path + "/rows?page=513&page_size=1").json()["rows"] == [["\ufeff512", " x "]]
        assert client.get(path + "/csv").content == raw


def test_disk_analysis_matches_existing_exact_algorithms(client):
    raw = (
        'id,measure,label,flag\r\n'
        '9007199254740992,1.000, a ,True\r\n'
        '9007199254740993,2.000,"含逗号,和\r\n换行",FALSE\r\n'
        '9007199254740992,1.000,a,true\r\n'
        ',1e-200,,\r\n'
        ' ,1e-200, ,\r\n'
    ).encode("utf-8")
    data = parse_csv(raw)
    result = client.post("/api/datasets?filename=analysis.csv", content=raw, headers=CSV_HEADERS)
    assert result.status_code == 201
    summary = result.json()
    path = "/api/datasets/" + summary["id"] + "/quality"
    assert summary["columns"] == [column.model_dump(mode="json") for column in describe_columns(data)]
    assert client.get(path).json() == quality_report(data).model_dump(mode="json")
    for fields in ([], ["id", "measure"]):
        expected = analyze_duplicates(data, DuplicateRequest(fields=fields))
        assert client.post(path + "/duplicates", json={"fields": fields}).json() == expected.model_dump(mode="json")
