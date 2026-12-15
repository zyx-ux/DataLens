from copy import deepcopy
from math import sqrt

import pytest
from pydantic import ValidationError

from app.csv_analysis import CsvData, DatasetError, parse_csv
from app.quality import (
    DuplicateRequest, OutlierRequest, analyze_duplicates, analyze_outliers, quality_report,
)


def test_overview_counts_cells_and_affected_rows_separately():
    data = parse_csv(
        b"day,x,y,label\n"
        b"2026-01-01,1,0,NA\n"
        b"2026-01-01,1,0,NA\n"
        b"2026-01-03,1,0, \n"
        b"2026-01-04,1,0,NA\n"
        b"2026-01-05,99,-70,NA\n"
        b"2026-01-06,,  ,NA\n"
    )
    original = deepcopy(data)
    report = quality_report(data)
    assert (report.row_count, report.column_count) == (6, 4)
    assert (report.missing_cells, report.missing_rate, report.missing_rows) == (3, 3/24, 2)
    assert (report.duplicate_rows, report.redundant_rows) == (2, 1)
    assert report.constant_fields == 1
    assert report.outlier_count == 2
    assert [field.outlier_count for field in report.fields] == [0, 1, 1, 0]
    assert report.heatmap[2].missing == [0, 0, 0, 1]
    assert report.heatmap[5].missing == [0, 1, 1, 0]
    x = report.fields[1]
    assert (x.count, x.missing, x.missing_rate, x.unique, x.unique_rate) == (5, 1, 1/6, 2, 2/5)
    assert analyze_outliers(data, OutlierRequest(field="x")).outlier_count == x.outlier_count
    assert data == original


def test_large_heatmap_bins_are_contiguous_and_include_the_last_partial_block():
    data = CsvData(["id", "x", "empty"], [[str(i), "" if i % 3 == 0 else "1", " "] for i in range(1001)])
    report = quality_report(data)
    bins = report.heatmap
    assert len(bins) <= 50
    assert (bins[0].start, bins[0].end, bins[0].missing) == (1, 21, [0, 7, 21])
    assert all(left.end + 1 == right.start for left, right in zip(bins, bins[1:]))
    assert (bins[-1].start, bins[-1].end, bins[-1].missing) == (988, 1001, [0, 5, 14])
    for i, field in enumerate(report.fields):
        assert sum(group.missing[i] for group in bins) == field.missing


def test_fields_sample_statistics_and_non_numeric_columns():
    data = parse_csv(
        b"x,one,empty,constant,flag,code,small\n"
        b"1,1,,0.1,TRUE,001,0.01\n"
        b"2,, ,0.1,true,002,0.02\n"
        b"3,,,0.1,True,001,0.03\n"
    )
    report = quality_report(data)
    x, one, empty, constant, flag, code, small = report.fields
    assert (x.variance, x.std) == (1.0, 1.0)
    assert one.constant and not one.zero_variance and one.variance is one.std is None
    assert empty.type == "unknown" and empty.unique_rate is None and not empty.constant
    assert empty.count == empty.unique == 0 and empty.missing_rate == 1
    assert constant.constant and constant.zero_variance and constant.variance == constant.std == 0
    assert flag.constant and not flag.zero_variance and flag.variance is flag.std is None
    assert code.type == "text" and code.unique_rate == 2/3 and code.variance is None
    assert small.variance == pytest.approx(0.0001)
    assert small.std == pytest.approx(0.01)
    assert report.constant_fields == 3


def test_entirely_missing_records_have_no_numeric_or_constant_fields():
    report = quality_report(parse_csv(b"a,b\n ,\n, \n"))
    assert (report.missing_rate, report.missing_rows, report.missing_cells) == (1, 2, 4)
    assert (report.constant_fields, report.outlier_count) == (0, 0)
    assert (report.duplicate_rows, report.redundant_rows) == (2, 1)
    assert all(field.unique_rate is None and not field.zero_variance for field in report.fields)


def test_duplicate_keys_use_trimmed_text_and_preview_uses_original_cells():
    data = parse_csv(b"id,note,t\n01, A ,1\n01,B,1\n01,A,1.0\n01,A,1\n, C,1\n ,C,1\n01,a,1\n")
    all_fields = analyze_duplicates(data, DuplicateRequest())
    assert all_fields.fields == data.columns
    assert (all_fields.duplicate_rows, all_fields.redundant_rows, all_fields.group_count) == (4, 2, 2)
    assert (all_fields.duplicate_rate, all_fields.redundant_rate) == (4/7, 2/7)
    assert [row.row_number for row in all_fields.preview] == [1, 4, 5, 6]
    assert all_fields.preview[0].values == ["01", " A ", "1"]
    selected = analyze_duplicates(data, DuplicateRequest(fields=["id", "note"]))
    assert (selected.duplicate_rows, selected.redundant_rows, selected.group_count) == (5, 3, 2)
    assert [row.first_row for row in selected.preview] == [1, 1, 1, 5, 5]
    assert [row.group_size for row in selected.preview] == [3, 3, 3, 2, 2]


def test_outliers_iqr_uses_linear_quantiles_and_strict_fences():
    data = parse_csv(b"x\n1\n2\n3\n4\n\"\"\n7\n")
    default = analyze_outliers(data, OutlierRequest(field="x"))
    assert default.box == [1, 2, 3, 4, 7]
    assert (default.lower, default.upper, default.outlier_count) == (-1, 7, 0)
    custom = analyze_outliers(data, OutlierRequest(field="x", threshold=1))
    assert (custom.count, custom.lower, custom.upper, custom.outlier_count) == (5, 0, 6, 1)
    assert [(p.row_number, p.value) for p in custom.preview] == [(6, 7)]
    even = analyze_outliers(parse_csv(b"x\n1\n2\n3\n4\n"), OutlierRequest(field="x"))
    assert even.box == [1, 1.75, 2.5, 3.25, 4]


def test_zscore_uses_population_standard_deviation_and_strict_threshold():
    data = parse_csv(b"x\n-1\n0\n1\n")
    default = analyze_outliers(data, OutlierRequest(field="x", method="zscore"))
    assert default.threshold == 3 and default.outlier_count == 0
    assert default.upper == pytest.approx(3 * sqrt(2/3))
    request = OutlierRequest(field="x", method="zscore", threshold=1)
    assert [p.value for p in analyze_outliers(data, request).preview] == [-1, 1]
    assert analyze_outliers(parse_csv(b"x\n-1\n1\n"), request).outlier_count == 0
    for raw in [b"x\n0.1\n0.1\n0.1\n", b"x\n7\n"]:
        result = analyze_outliers(parse_csv(raw), request)
        assert result.lower == result.upper
        assert result.outlier_count == 0


def test_outlier_directions_preserve_centered_comparisons_at_large_offsets():
    data = parse_csv(b"x\n10000000000000000\n10000000000000002\n10000000000000004\n")
    result = analyze_outliers(data, OutlierRequest(field="x", method="zscore", threshold=1))
    assert result.outlier_count == 2
    # Rounded display fences coincide with the extremes. Classification must
    # keep the comparisons made on centered values during detection.
    assert result.lower == result.preview[0].value
    assert result.upper == result.preview[1].value
    assert [(point.row_number, point.direction) for point in result.preview] == [(1, "lower"), (3, "upper")]


def test_iqr_preview_distinguishes_both_outlier_directions():
    data = parse_csv(b"x\n-5\n0\n0\n0\n0\n0\n5\n")
    result = analyze_outliers(data, OutlierRequest(field="x"))
    assert [(point.row_number, point.direction) for point in result.preview] == [(1, "lower"), (7, "upper")]


def test_preview_limits_do_not_truncate_totals():
    data = parse_csv(b"x\n" + b"0\n" * 500 + b"5\n" * 120)
    duplicates = analyze_duplicates(data, DuplicateRequest())
    assert (duplicates.duplicate_rows, duplicates.redundant_rows) == (620, 618)
    assert len(duplicates.preview) == 50 and duplicates.preview[-1].group_size == 500
    outliers = analyze_outliers(data, OutlierRequest(field="x"))
    assert outliers.outlier_count == 120 and len(outliers.preview) == 100
    assert outliers.preview[-1].row_number == 600


@pytest.mark.parametrize("exponent", [308, -300])
def test_extreme_numeric_columns_do_not_report_false_zero_variance(exponent):
    data = parse_csv(f"x\n-1e{exponent}\n1e{exponent}\n".encode())
    x = quality_report(data).fields[0]
    assert x.variance is None and not x.zero_variance
    assert x.std == pytest.approx(sqrt(2) * 10.0**exponent, abs=0)
    result = analyze_outliers(data, OutlierRequest(field="x"))
    assert result.outlier_count == 0 and result.box[2] == 0
    if exponent == 308:
        assert result.lower is result.upper is None


def test_close_tiny_values_do_not_get_flagged_due_to_underflow():
    data = parse_csv(b"x\n1e-150\n1.0000000000000005e-150\n1.000000000000001e-150\n")
    field = quality_report(data).fields[0]
    assert field.variance is None and field.std > 0
    result = analyze_outliers(data, OutlierRequest(field="x", method="zscore"))
    assert result.outlier_count == 0


def test_reject_empty_data_and_invalid_fields():
    with pytest.raises(DatasetError, match="至少一条"):
        quality_report(CsvData(["x"], []))
    data = parse_csv(b"txt,empty\nabc,\n")
    for name in ["other", "txt", "empty"]:
        with pytest.raises(DatasetError) as error:
            analyze_outliers(data, OutlierRequest(field=name))
        assert (error.value.code, error.value.status) == ("invalid_field", 422)
    for fields in [["other"], ["txt", "txt"]]:
        with pytest.raises(DatasetError) as error:
            analyze_duplicates(data, DuplicateRequest(fields=fields))
        assert (error.value.code, error.value.status) == ("invalid_field", 422)


@pytest.mark.parametrize("value", [0, -1, 1e7, True, float("nan"), float("inf"), None, "1"])
def test_threshold_validation(value):
    with pytest.raises(ValidationError):
        OutlierRequest(field="x", threshold=value)
