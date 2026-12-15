"""End-to-end read-only checks on a synthetic observation table."""
import pytest
from fastapi.testclient import TestClient

from app.main import create_app


OBSERVATIONS = b"""time,site,value,constant,notes
2026-01-01,A,1,0.1,
2026-01-01,A,1,0.1,
2026-01-02,A,2,0.1,ok
2026-01-05,A,3,0.1,ok
2026-01-01,B,2,0.1,ok
2026-01-03,B,99,0.1,ok
2026-01-04,B,,0.1,NA
"""


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path)) as connection:
        yield connection


def test_quality_workflow_keeps_original_bytes_and_summary(client, tmp_path):
    uploaded = client.post("/api/datasets?filename=observations.csv", content=OBSERVATIONS,
                           headers={"Content-Type": "text/csv"})
    assert uploaded.status_code == 201
    summary = uploaded.json()
    base = f"/api/datasets/{summary['id']}"
    quality = f"{base}/quality"
    report = client.get(quality).json()
    assert report["row_count"] == 7 and report["column_count"] == 5
    assert report["missing_cells"] == report["missing_rows"] == 3
    assert report["missing_rate"] == pytest.approx(3 / 35)
    assert report["duplicate_rows"] == 2 and report["redundant_rows"] == 1
    assert report["outlier_count"] == report["constant_fields"] == 1
    assert report["fields"][3]["zero_variance"] is True
    assert report["heatmap"][-1]["missing"] == [0, 0, 1, 0, 0]

    full = client.post(f"{quality}/duplicates", json={}).json()
    assert full["duplicate_rows"] == 2 and full["redundant_rows"] == 1
    by_site = client.post(f"{quality}/duplicates", json={"fields": ["site", "constant"]}).json()
    assert by_site["group_count"] == 2 and by_site["redundant_rows"] == 5
    assert by_site["preview"][4]["first_row"] == 5

    for params in [{"field": "value"}, {"field": "value", "method": "zscore", "threshold": 2}]:
        outliers = client.post(f"{quality}/outliers", json=params).json()
        assert outliers["outlier_count"] == 1 and outliers["count"] == 6
        assert outliers["preview"] == [{"row_number": 6, "value": 99, "direction": "upper"}]
    time = client.post(f"{quality}/time", json={"field": "time", "group_field": "site"}).json()
    assert time["totals"]["missing_points"] == 3
    assert time["totals"]["duplicate_rows"] == 2
    assert time["totals"]["max_gap"] == 2
    assert time["groups"][0]["gaps"][0]["start"] == "2026-01-03T00:00:00Z"
    assert client.get(base).json() == summary
    assert client.get(f"{base}/rows").json()["rows"][6][-1] == "NA"
    assert (tmp_path / "uploads" / f"{summary['id']}.csv").read_bytes() == OBSERVATIONS


def test_outlier_api_reports_direction_independently_of_rounded_fences(client, tmp_path):
    payload = b"x\n10000000000000000\n10000000000000002\n10000000000000004\n"
    uploaded = client.post("/api/datasets?filename=offset.csv", content=payload,
                           headers={"Content-Type": "text/csv"})
    assert uploaded.status_code == 201
    dataset_id = uploaded.json()["id"]
    response = client.post(f"/api/datasets/{dataset_id}/quality/outliers",
                           json={"field": "x", "method": "zscore", "threshold": 1})
    assert response.status_code == 200
    result = response.json()
    assert result["outlier_count"] == 2
    assert result["preview"] == [
        {"row_number": 1, "value": 10000000000000000, "direction": "lower"},
        {"row_number": 3, "value": 10000000000000004, "direction": "upper"},
    ]
    assert result["lower"] == result["preview"][0]["value"]
    assert result["upper"] == result["preview"][1]["value"]
    assert (tmp_path / "uploads" / f"{dataset_id}.csv").read_bytes() == payload


@pytest.mark.parametrize(("action", "body"), [
    ("duplicates", {"fields": ["invalid"]}),
    ("duplicates", {"fields": ["year", "year"]}),
    ("outliers", {"field": "year", "method": "unknown"}),
    ("outliers", {"field": "year", "threshold": 0}),
    ("outliers", {"field": "species"}),
    ("time", {"field": "year", "group_field": "year"}),
    ("time", {"field": "year", "interval_seconds": 1.5}),
    ("time", {"field": "year", "page_size": 101}),
])
def test_quality_validation(client, action, body):
    response = client.post(f"/api/datasets/sample/quality/{action}", json=body)
    assert response.status_code == 422
    assert response.json()["message"]


def test_unknown_unavailable_and_sample(client, tmp_path):
    assert client.get("/api/datasets/sample/quality").json()["missing_cells"] == 14
    assert client.get("/api/datasets/unknown/quality").status_code == 404
    assert client.post("/api/datasets/unknown/quality/duplicates", json={}).status_code == 404
    result = client.post("/api/datasets?filename=t.csv", content=b"n\n1\n", headers={"Content-Type": "text/csv"})
    dataset_id = result.json()["id"]
    (tmp_path / "uploads" / f"{dataset_id}.csv").unlink()
    response = client.get(f"/api/datasets/{dataset_id}/quality")
    assert response.status_code == 500 and response.json()["code"] == "file_unavailable"
