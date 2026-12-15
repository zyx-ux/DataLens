from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.csv_analysis import CsvData, DatasetError, parse_csv
from app.time_quality import TimeRequest, analyze_time


def test_grouped_counts_and_gaps_are_independent_of_pagination_and_input_order():
    data = parse_csv(
        b"site,time\n"
        b" A ,2024-01-05\nB,2024-01-03\nA,2024-01-01T08:00:00+08:00\n"
        b"A,2024-01-01T00:00:00Z\nA, 2024-01-01 \nA,2024-01-04\nA,NA\nA, \n"
        b"B,2024-01-01\nB,2024-01-06\n ,2024-01-01\n,2024-01-01\n"
    )
    original = deepcopy(data)

    def report(page):
        return analyze_time(data, TimeRequest(field="time", group_field="site", page_size=1, page=page))

    first, second, third, beyond = (report(page) for page in range(1, 5))
    assert data == original
    assert first.group_count == 3
    assert first.totals == second.totals == third.totals == beyond.totals
    assert first.totals.model_dump() == {
        "row_count": 12, "valid_count": 10, "missing_count": 1, "invalid_count": 1,
        "unique_count": 7, "duplicate_rows": 5, "redundant_rows": 3, "off_grid_count": 0,
        "missing_points": 5, "gap_count": 3, "max_gap": 2, "analyzable_groups": 2,
    }
    a, b, blank = first.groups[0], second.groups[0], third.groups[0]
    assert (a.group, b.group, blank.group) == ("A", "B", "")
    assert (a.valid_count, a.unique_count, a.duplicate_rows, a.redundant_rows) == (5, 3, 3, 2)
    assert a.model_dump(mode="json")["gaps"] == [
        {"start": "2024-01-02T00:00:00Z", "end": "2024-01-03T00:00:00Z", "length": 2}
    ]
    assert [gap.length for gap in b.gaps] == [1, 2]
    assert blank.start == blank.end
    assert blank.analyzable_groups == 0
    assert blank.duplicate_rows == 2
    assert beyond.groups == []


def test_distinct_off_grid_times_do_not_fill_or_split_gaps():
    data = parse_csv(
        b"t\n2024-01-01T00:00:00.001\n2024-01-01T00:00:10.001001\n"
        b"2024-01-01T00:00:10.001001\n2024-01-01T00:00:30.001\n2024-01-01T00:00:42.001\n"
    )
    group = analyze_time(data, TimeRequest(field="t", interval_seconds=10)).groups[0]
    assert group.group is None
    assert (group.off_grid_count, group.redundant_rows, group.missing_points) == (2, 1, 3)
    assert [gap.length for gap in group.gaps] == [2, 1]
    assert group.gaps[-1].start == group.gaps[-1].end == datetime(2024, 1, 1, 0, 0, 40, 1000, UTC)


def test_no_usable_timestamps():
    data = parse_csv(b't\n \t \n""\n123456789\n2024-02-30\n0001-01-01T00:00+01:00\n')
    report = analyze_time(data, TimeRequest(field="t"))
    group = report.groups[0]
    assert (group.missing_count, group.invalid_count, group.valid_count) == (2, 3, 0)
    assert group.start is group.end is None
    assert not group.gaps
    assert report.totals.analyzable_groups == 0


def test_gap_counts_cover_all_intervals_but_only_first_twenty_are_previewed():
    start = datetime(2024, 1, 1, tzinfo=UTC)
    data = CsvData(["t"], [[(start + timedelta(seconds=i)).isoformat()] for i in [*range(0, 41, 2), 51]])
    result = analyze_time(data, TimeRequest(field="t", interval_seconds=1))
    assert (result.totals.gap_count, result.totals.max_gap, result.totals.missing_points) == (21, 10, 30)
    assert len(result.groups[0].gaps) == 20
    assert result.groups[0].gaps[-1].end == start + timedelta(seconds=39)


def test_wide_time_span_uses_integer_grid_indices():
    data = parse_csv(b"t\n0001-01-01\n9999-12-31T23:59:59.999999Z\n")
    group = analyze_time(data, TimeRequest(field="t", interval_seconds=1)).groups[0]
    assert group.off_grid_count == 1
    assert group.max_gap == group.missing_points == (datetime.max - datetime.min) // timedelta(seconds=1)
    assert group.gaps[0].end == datetime(9999, 12, 31, 23, 59, 59, tzinfo=UTC)


@pytest.mark.parametrize("parameters", [
    {"interval_seconds": 0}, {"interval_seconds": 31_536_001}, {"interval_seconds": True},
    {"interval_seconds": 1.5}, {"page_size": 101}, {"page": 0}, {"extra": "unknown"},
])
def test_invalid_request_parameters(parameters):
    with pytest.raises(ValidationError):
        TimeRequest(field="t", **parameters)


@pytest.mark.parametrize(("field", "group_field"), [("bad", None), ("t", "bad"), ("t", "t")])
def test_invalid_field_selection(field, group_field):
    with pytest.raises(DatasetError) as error:
        analyze_time(parse_csv(b"t\n2024-01-01\n"), TimeRequest(field=field, group_field=group_field))
    assert (error.value.code, error.value.status) == ("invalid_field", 422)


def test_empty_data():
    with pytest.raises(DatasetError) as error:
        analyze_time(CsvData(["t"], []), TimeRequest(field="t"))
    assert error.value.code == "empty_dataset"
