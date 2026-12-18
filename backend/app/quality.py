"""Read-only diagnostics on the original CSV records."""

from collections import Counter
from dataclasses import dataclass
from math import ceil, sqrt
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field

from .csv_analysis import MAX_COLUMNS, CsvData, DatasetError, FieldType, finite_float, infer_type, scaled_values

MAX_HEAT_BINS = 50
DUPLICATE_PREVIEW = 50
OUTLIER_PREVIEW = 100
IQR_FACTOR = 1.5
Method = Literal["iqr", "zscore"]


class FieldQuality(BaseModel):
    name: str
    type: FieldType
    count: int
    missing: int
    missing_rate: float
    unique: int
    unique_rate: float | None
    variance: float | None
    std: float | None
    constant: bool
    zero_variance: bool
    outlier_count: int


class HeatBin(BaseModel):
    start: int
    end: int
    missing: list[int]


class QualityReport(BaseModel):
    row_count: int
    column_count: int
    missing_cells: int
    missing_rate: float
    missing_rows: int
    duplicate_rows: int
    redundant_rows: int
    outlier_count: int
    constant_fields: int
    fields: list[FieldQuality]
    heatmap: list[HeatBin]


class DuplicateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    fields: list[str] = Field(default_factory=list, max_length=MAX_COLUMNS)


class DuplicateRow(BaseModel):
    row_number: int
    first_row: int
    group_size: int
    values: list[str]


class DuplicateReport(BaseModel):
    fields: list[str]
    duplicate_rows: int
    duplicate_rate: float
    redundant_rows: int
    redundant_rate: float
    group_count: int
    preview: list[DuplicateRow]


class OutlierRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    field: str = Field(min_length=1)
    method: Method = "iqr"
    threshold: float = Field(
        default_factory=lambda data: 3.0 if data["method"] == "zscore" else IQR_FACTOR,
        gt=0, le=1e6, allow_inf_nan=False,
    )


class OutlierPoint(BaseModel):
    row_number: int
    value: float
    direction: Literal["lower", "upper"]


class OutlierReport(BaseModel):
    field: str
    method: Method
    threshold: float
    count: int
    outlier_count: int
    lower: float | None
    upper: float | None
    box: list[float]
    preview: list[OutlierPoint]


def _validate(data: CsvData, fields: list[str]) -> None:
    if not data.columns or not data.rows:
        raise DatasetError("empty_dataset", "CSV 需包含至少一条数据记录。")
    if len(set(fields)) != len(fields):
        raise DatasetError("invalid_field", "请勿重复选择同一字段。", 422)
    if not set(fields).issubset(data.columns):
        raise DatasetError("invalid_field", "所选字段不存在，请重新选择。", 422)


def analyze_duplicates(data: CsvData, options: DuplicateRequest) -> DuplicateReport:
    fields = options.fields or data.columns
    _validate(data, fields)
    positions = [data.columns.index(name) for name in fields]
    # Match text before type inference, preserving e.g. "1" vs "1.0" and leading zeros.
    keys = [tuple(row[i].strip() for i in positions) for row in data.rows]
    sizes = Counter(keys)
    total = len(keys)
    participating = sum(size for size in sizes.values() if size > 1)
    redundant = total - len(sizes)
    preview = []
    first_rows = {}
    for number, key in enumerate(keys, start=1):
        size = sizes[key]
        if size > 1:
            preview.append(DuplicateRow(
                row_number=number,
                first_row=first_rows.setdefault(key, number),
                group_size=size,
                values=data.rows[number - 1],
            ))
            if len(preview) == DUPLICATE_PREVIEW:
                break
    return duplicate_result(fields, total, participating, redundant, preview)


def duplicate_result(fields, total, participating, redundant, preview) -> DuplicateReport:
    return DuplicateReport(
        fields=fields,
        duplicate_rows=participating,
        duplicate_rate=participating / total,
        redundant_rows=redundant,
        redundant_rate=redundant / total,
        group_count=participating - redundant,
        preview=preview,
    )


@dataclass
class _NumericAnalysis:
    variance: float | None
    std: float | None
    box: list[float]
    lower: float | None
    upper: float | None
    flagged: np.ndarray
    below: np.ndarray


def _numeric(values: pd.Series, method: Method, threshold: float) -> _NumericAnalysis:
    y, scale = scaled_values(values)
    q1, median, q3 = np.quantile(y, [0.25, 0.5, 0.75]).tolist()
    # Center on the median to avoid spurious variance for repeated decimal values.
    deviations = y - median
    variance = std = None
    if len(values) >= 2:
        sample_var = float(deviations.var(ddof=1))
        std = finite_float(sqrt(sample_var) * scale)
        variance = finite_float(sample_var * scale * scale)
        if variance == 0 and values.nunique() > 1:
            # Underflow or different large integers rounded to the same float.
            variance = None
            if std == 0:
                std = None

    if method == "iqr":
        margin = threshold * (q3 - q1)
        lower, upper = q1 - margin, q3 + margin
        below, above = y < lower, y > upper
    else:
        mean = float(deviations.mean())
        margin = threshold * float(deviations.std(ddof=0))
        lower, upper = median + mean - margin, median + mean + margin
        centered = deviations - mean
        below, above = centered < -margin, centered > margin

    return _NumericAnalysis(
        variance=variance,
        std=std,
        box=[float(values.min()), q1 * scale, median * scale, q3 * scale, float(values.max())],
        lower=finite_float(lower * scale),
        upper=finite_float(upper * scale),
        flagged=below | above,
        below=below,
    )


def analyze_outliers(data: CsvData, options: OutlierRequest) -> OutlierReport:
    _validate(data, [options.field])
    i = data.columns.index(options.field)
    column = pd.Series([row[i].strip() for row in data.rows], dtype="str")
    kind, values = infer_type(column[column.ne("")], data.types.get(options.field))
    if kind not in ("integer", "number"):
        raise DatasetError("invalid_field", "请选择至少包含一个有效值的数值字段。", 422)
    stats = _numeric(values, options.method, options.threshold)
    positions = np.flatnonzero(stats.flagged)
    return OutlierReport(
        field=options.field,
        method=options.method,
        threshold=options.threshold,
        count=len(values),
        outlier_count=len(positions),
        lower=stats.lower,
        upper=stats.upper,
        box=stats.box,
        preview=[
            OutlierPoint(
                row_number=int(values.index[pos]) + 1,
                value=float(values.iloc[pos]),
                direction="lower" if stats.below[pos] else "upper",
            )
            for pos in positions[:OUTLIER_PREVIEW]
        ],
    )


def _field_quality(name: str, column: pd.Series, declared: FieldType | None) -> FieldQuality:
    kind, values = infer_type(column[column.ne("")], declared)
    return field_quality(name, kind, values, len(column), int(values.nunique()))


def field_quality(name: str, kind: FieldType, values: pd.Series, row_count: int, unique: int) -> FieldQuality:
    count = len(values)
    missing = row_count - count
    stats = _numeric(values, "iqr", IQR_FACTOR) if kind in ("integer", "number") else None
    return FieldQuality(
        name=name,
        type=kind,
        count=count,
        missing=missing,
        missing_rate=missing / row_count,
        unique=unique,
        unique_rate=unique / count if count else None,
        variance=stats.variance if stats else None,
        std=stats.std if stats else None,
        constant=unique == 1,
        zero_variance=stats is not None and stats.variance == 0,
        outlier_count=int(stats.flagged.sum()) if stats else 0,
    )


def quality_report(data: CsvData) -> QualityReport:
    duplicates = analyze_duplicates(data, DuplicateRequest())
    frame = pd.DataFrame(data.rows, columns=data.columns, dtype="str").apply(lambda col: col.str.strip())
    fields = [_field_quality(name, frame[name], data.types.get(name)) for name in data.columns]
    mask = frame.eq("").to_numpy(dtype=bool)
    missing = int(mask.sum())
    step = ceil(len(frame) / MAX_HEAT_BINS)
    return QualityReport(
        row_count=len(frame),
        column_count=len(fields),
        missing_cells=missing,
        missing_rate=missing / mask.size,
        missing_rows=int(mask.any(axis=1).sum()),
        duplicate_rows=duplicates.duplicate_rows,
        redundant_rows=duplicates.redundant_rows,
        outlier_count=sum(field.outlier_count for field in fields),
        constant_fields=sum(field.constant for field in fields),
        fields=fields,
        heatmap=[
            HeatBin(
                start=start + 1,
                end=min(start + step, len(frame)),
                missing=mask[start : start + step].sum(axis=0).tolist(),
            )
            for start in range(0, len(frame), step)
        ],
    )
