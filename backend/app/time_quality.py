"""Read-only, fixed-interval checks on timestamps in the original CSV."""

from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from itertools import pairwise

from pydantic import BaseModel, ConfigDict, Field

from .csv_analysis import ISO_DATE, MAX_ROWS, CsvData, DatasetError

GAP_PREVIEW_LIMIT = 20


class TimeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    field: str = Field(min_length=1)
    group_field: str | None = Field(default=None, min_length=1)
    interval_seconds: int = Field(default=86_400, ge=1, le=31_536_000)
    page: int = Field(default=1, ge=1, le=MAX_ROWS)
    page_size: int = Field(default=20, ge=1, le=100)


class TimeCounts(BaseModel):
    row_count: int = 0
    valid_count: int = 0
    invalid_count: int = 0
    missing_count: int = 0
    unique_count: int = 0
    duplicate_rows: int = 0
    redundant_rows: int = 0
    off_grid_count: int = 0
    missing_points: int = 0
    gap_count: int = 0
    max_gap: int = 0
    analyzable_groups: int = 0


class TimeGap(BaseModel):
    start: datetime
    end: datetime
    length: int


class TimeGroup(TimeCounts):
    group: str | None
    start: datetime | None
    end: datetime | None
    gaps: list[TimeGap]


class TimeReport(TimeRequest):
    group_count: int
    totals: TimeCounts
    groups: list[TimeGroup]


def _to_utc(value: str) -> datetime | None:
    if not ISO_DATE.fullmatch(value):
        return None
    try:
        stamp = datetime.fromisoformat(value)
        return stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)
    except (ValueError, OverflowError):
        # Converting a timestamp at the limits of years 1–9999 can cross a year boundary.
        return None


def _analyze_group(group: str | None, values: list[str], step: timedelta, preview: bool) -> TimeGroup:
    frequencies: Counter[datetime] = Counter()
    missing = invalid = 0
    for value in values:
        value = value.strip()
        if not value:
            missing += 1
        elif (stamp := _to_utc(value)) is None:
            invalid += 1
        else:
            frequencies[stamp] += 1

    times = sorted(frequencies)
    valid = len(values) - missing - invalid
    result = TimeGroup(
        group=group, row_count=len(values), valid_count=valid, missing_count=missing, invalid_count=invalid,
        unique_count=len(times), duplicate_rows=sum(n for n in frequencies.values() if n > 1),
        redundant_rows=valid - len(times), analyzable_groups=int(len(times) >= 2),
        start=times[0] if times else None, end=times[-1] if times else None, gaps=[],
    )
    if len(times) < 2:
        return result

    # Only store observed grid indices. The sentinel includes the last expected
    # slot even when the final observed timestamp is off the grid.
    origin = times[0]
    slots = []
    for stamp in times:
        slot, remainder = divmod(stamp - origin, step)
        if remainder:
            result.off_grid_count += 1
        else:
            slots.append(slot)
    slots.append((times[-1] - origin) // step + 1)
    for left, right in pairwise(slots):
        length = right - left - 1
        if length == 0:
            continue
        result.gap_count += 1
        result.missing_points += length
        result.max_gap = max(result.max_gap, length)
        if preview and len(result.gaps) < GAP_PREVIEW_LIMIT:
            result.gaps.append(TimeGap(
                start=origin + step * (left + 1), end=origin + step * (right - 1), length=length,
            ))
    return result


def analyze_time(data: CsvData, options: TimeRequest) -> TimeReport:
    if not data.rows:
        raise DatasetError("empty_dataset", "CSV 需包含至少一条数据记录。")
    if options.field not in data.columns:
        raise DatasetError("invalid_field", "请选择数据集中存在的时间字段。", 422)
    if options.group_field is not None and options.group_field not in data.columns:
        raise DatasetError("invalid_field", "请选择数据集中存在的分组字段。", 422)
    if options.group_field == options.field:
        raise DatasetError("invalid_field", "分组字段与时间字段不能相同。", 422)

    field = data.columns.index(options.field)
    group_field = data.columns.index(options.group_field) if options.group_field is not None else None
    series: dict[str | None, list[str]] = defaultdict(list)
    for row in data.rows:
        key = row[group_field].strip() if group_field is not None else None
        series[key].append(row[field])

    step = timedelta(seconds=options.interval_seconds)
    offset = (options.page - 1) * options.page_size
    groups = []
    totals = TimeCounts()
    for index, (key, values) in enumerate(series.items()):
        visible = offset <= index < offset + options.page_size
        result = _analyze_group(key, values, step, visible)
        for name in TimeCounts.model_fields:
            previous, current = getattr(totals, name), getattr(result, name)
            setattr(totals, name, max(previous, current) if name == "max_gap" else previous + current)
        if visible:
            groups.append(result)
    return TimeReport(**options.model_dump(), group_count=len(series), totals=totals, groups=groups)
