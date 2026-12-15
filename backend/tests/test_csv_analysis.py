import pytest

from app import csv_analysis
from app.csv_analysis import DatasetError, describe_columns, parse_csv


def test_rows_keep_quoted_text_and_utf8_bom():
    data = parse_csv('\ufeff 编号 ,文本\r\n001,"带逗号,和\r\n换行"\r\n\r\n'.encode())
    assert data.columns == ["编号", "文本"]
    assert data.rows == [["001", "带逗号,和\r\n换行"]]


def test_inference_and_descriptive_statistics():
    data = parse_csv(
        b"integer,number,boolean,datetime,identifier,mixed,blank,single\n"
        b"1,0.5,TRUE,2025-01-01,001,1, ,5\n"
        b"2,1e0,false,2025-01-02T12:00:00Z,002,x,,\n"
        b"3,1.5, true ,2025-01-03,001,NA,  ,\n"
        b"4,,false,2025-01-04,001,x,,\n"
    )
    columns = {column.name: column for column in describe_columns(data)}
    assert [column.type for column in columns.values()] == [
        "integer", "number", "boolean", "datetime", "text", "text", "unknown", "integer"
    ]
    assert columns["integer"].numeric.model_dump() == pytest.approx({
        "mean": 2.5, "std": 1.2909944487358056, "min": 1,
        "q1": 1.75, "median": 2.5, "q3": 3.25, "max": 4,
    })
    assert (columns["number"].count, columns["number"].missing) == (3, 1)
    assert columns["boolean"].unique == 2
    assert (columns["identifier"].top, columns["identifier"].frequency) == ("001", 3)
    assert columns["mixed"].count == 4
    assert columns["blank"].missing == 4
    assert columns["single"].numeric.std is None


def test_extreme_numeric_values_stay_json_compatible():
    columns = describe_columns(parse_csv(b"measurement\n-1e308\n1e308\n"))
    values = columns[0].numeric
    assert values.mean == 0
    assert values.std == pytest.approx(1.4142135623730951e308)
    assert values.median == 0


def test_decimal_constants_and_tiny_measurements_have_correct_sample_spread():
    constant, tiny = describe_columns(parse_csv(b"constant,tiny\n0.1,0\n0.1,1e-200\n0.1,2e-200\n"))
    assert constant.numeric.std == 0
    assert tiny.numeric.std == pytest.approx(1e-200, abs=0)


@pytest.mark.parametrize(("raw", "code"), [
    (b"\xff\xfe", "invalid_encoding"),
    (b"a,\n1,2", "invalid_header"),
    (b"a, a\n1,2", "invalid_header"),
    (b"a,b\n1", "invalid_row"),
    (b'a,b\n1,"open', "invalid_csv"),
    (b"a\n\x00", "invalid_csv"),
    (b"a,b\n\n", "empty_dataset"),
])
def test_invalid_files(raw, code):
    with pytest.raises(DatasetError, match=".+") as error:
        parse_csv(raw)
    assert error.value.code == code


@pytest.mark.parametrize(("limit", "raw"), [
    ("MAX_COLUMNS", b"a,b\n1,2"),
    ("MAX_ROWS", b"a\n1\n2"),
    ("MAX_CELLS", b"a,b\n1,2"),
])
def test_table_dimension_limits(monkeypatch, limit, raw):
    monkeypatch.setattr(csv_analysis, limit, 1)
    with pytest.raises(DatasetError) as error:
        parse_csv(raw)
    assert (error.value.status, error.value.code) == (413, "dataset_too_large")
