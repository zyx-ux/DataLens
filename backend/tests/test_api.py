import pytest
from fastapi.testclient import TestClient

from app.main import create_app

CSV_HEADERS = {"content-type": "text/csv"}


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, max_upload_bytes=1024)) as connection:
        yield connection


def test_health_configuration_and_sample(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/config").json() == {"max_upload_bytes": 1024}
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
