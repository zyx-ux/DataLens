import csv
import io
import re
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

import numpy as np
import pandas as pd
from pydantic import BaseModel

MAX_ROWS = 100_000
MAX_COLUMNS = 128
MAX_CELLS = 500_000
INTEGER = re.compile(r"[+-]?(?:0|[1-9][0-9]*)")
NUMBER = re.compile(r"[+-]?(?:(?:0|[1-9][0-9]*)(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
ISO_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9]{2}:[0-9]{2}.*)?")
FieldType = Literal["integer", "number", "boolean", "datetime", "text", "unknown"]


class DatasetError(Exception):
    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.status = status


@dataclass
class CsvData:
    columns: list[str]
    rows: list[list[str]]
    types: dict[str, FieldType] = field(default_factory=dict)


class NumericStats(BaseModel):
    mean: float | None
    std: float | None
    min: float
    q1: float | None
    median: float | None
    q3: float | None
    max: float


class ColumnStats(BaseModel):
    name: str
    type: FieldType
    count: int
    missing: int
    unique: int
    top: str | None = None
    frequency: int | None = None
    numeric: NumericStats | None = None


def parse_csv(raw: bytes, *, max_rows: int | None = None, max_cells: int | None = None) -> CsvData:
    max_rows = max_rows or MAX_ROWS
    max_cells = max_cells or MAX_CELLS
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DatasetError("invalid_encoding", "请将 CSV 保存为 UTF-8 或 UTF-8 BOM 编码后重新上传。") from exc
    if "\x00" in text:
        raise DatasetError("invalid_csv", "CSV 包含无效的空字符。")

    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    try:
        columns = [name.strip() for name in next(reader, [])]
        if not columns or "" in columns or len(set(columns)) != len(columns):
            raise DatasetError("invalid_header", "第一行必须包含非空且互不重复的列名。")
        if len(columns) > MAX_COLUMNS:
            raise DatasetError("dataset_too_large", f"CSV 最多支持 {MAX_COLUMNS:,} 列。", 413)

        rows: list[list[str]] = []
        row_limit = min(max_rows, max_cells // len(columns))
        for row in reader:
            if not row:
                continue
            if len(row) != len(columns):
                raise DatasetError("invalid_row", f"第 {reader.line_num:,} 行所处记录的字段数与表头不一致。")
            if len(rows) == row_limit:
                raise DatasetError(
                    "dataset_too_large", f"CSV 最多支持 {max_rows:,} 行及 {max_cells:,} 个数据单元格。", 413
                )
            rows.append(row)
    except csv.Error as exc:
        raise DatasetError("invalid_csv", f"CSV 第 {reader.line_num:,} 行附近的格式无效或字段过长。") from exc

    if not rows:
        raise DatasetError("empty_dataset", "CSV 需包含至少一条数据记录。")
    return CsvData(columns, rows)


def is_iso_datetime(value: str) -> bool:
    if not ISO_DATE.fullmatch(value):
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def safe_number(text: str) -> bool:
    """Reject silent loss of significant digits, including adjacent large IDs."""
    if len(text) < 16 and INTEGER.fullmatch(text):
        return True
    try:
        exact = Decimal(text)
        number = float(text)
        if not np.isfinite(number) or Decimal(str(number)) != exact:
            return False
        if exact.copy_abs() >= 2**53 and (INTEGER.fullmatch(text) or exact.adjusted() <= 19):
            return exact == Decimal.from_float(number) and exact.copy_abs() < 2**64
        return True
    except (InvalidOperation, ValueError, OverflowError):
        return False


def infer_type(values: pd.Series, declared: FieldType | None = None) -> tuple[FieldType, pd.Series]:
    if values.empty:
        return "unknown", values
    if declared == "text":
        return "text", values
    lowered = values.str.casefold()
    if lowered.isin(["true", "false"]).all():
        return "boolean", lowered
    if values.str.fullmatch(NUMBER).all():
        if all(safe_number(text) for text in values):
            numeric = values.astype(float)
            if declared != "number" and values.str.fullmatch(INTEGER).all():
                return "integer", numeric
            return "number", numeric
    if values.map(is_iso_datetime).all():
        return "datetime", values
    return "text", values


def finite_float(value: float) -> float | None:
    return float(value) if np.isfinite(value) else None


def scaled_values(values: pd.Series) -> tuple[np.ndarray, float]:
    """Keep intermediate squared deviations in the representable range."""
    floats = values.to_numpy(dtype=float)
    magnitude = float(np.max(np.abs(floats)))
    scale = magnitude if magnitude > 1e150 or 0 < magnitude < 1e-130 else 1.0
    return floats / scale, scale


def describe_numeric(values: pd.Series) -> NumericStats:
    scaled, scale = scaled_values(values)
    q1, median, q3 = np.quantile(scaled, [0.25, 0.5, 0.75]).tolist()
    # Center before computing the sample spread so repeated decimals give exactly zero.
    std = float((scaled - median).std(ddof=1)) * scale if len(values) > 1 else None
    return NumericStats(
        mean=finite_float(float(scaled.mean()) * scale),
        std=finite_float(std) if std is not None else None,
        min=float(values.min()),
        q1=finite_float(q1 * scale),
        median=finite_float(median * scale),
        q3=finite_float(q3 * scale),
        max=float(values.max()),
    )


def describe_columns(data: CsvData) -> list[ColumnStats]:
    frame = pd.DataFrame(data.rows, columns=data.columns, dtype="str")
    columns = []
    for name in data.columns:
        trimmed = frame[name].str.strip()
        present = trimmed[trimmed.ne("")]
        kind, values = infer_type(present, data.types.get(name))
        column = ColumnStats(
            name=name,
            type=kind,
            count=len(values),
            missing=len(frame) - len(values),
            unique=int(values.nunique()),
        )
        if kind in ("integer", "number"):
            column.numeric = describe_numeric(values)
        elif not values.empty:
            frequencies = values.value_counts()
            column.top = str(frequencies.index[0])
            column.frequency = int(frequencies.iloc[0])
        columns.append(column)
    return columns
