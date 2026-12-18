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

MAX_ROWS = 1_000_000
MAX_COLUMNS = 500
MAX_CELLS = 20_000_000
# Keep records accepted under the historical 10 MiB file ceiling readable.
MAX_RECORD_CHARS = 10 * 2**20
INDEX_STRIDE = 512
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


class CsvReader:
    def __init__(self, stream, *, max_rows=None, max_cells=None, max_columns=None, index=False):
        self.stream = stream
        self.record_chars = 0
        # Using readline explicitly keeps TextIOWrapper.tell() available for checkpoints.
        self.reader = csv.reader(iter(self._line, ""), strict=True)
        self.columns = [name.strip() for name in self._record() or []]
        width = len(self.columns)
        if not width or "" in self.columns or len(set(self.columns)) != width:
            raise DatasetError("invalid_header", "第一行必须包含非空且互不重复的列名。")
        max_columns = MAX_COLUMNS if max_columns is None else max_columns
        if width > max_columns:
            raise DatasetError("dataset_too_large", f"CSV 有 {width:,} 列，当前最多支持 {max_columns:,} 列。", 413)
        self.max_rows = MAX_ROWS if max_rows is None else max_rows
        self.max_cells = MAX_CELLS if max_cells is None else max_cells
        self.row_limit = min(self.max_rows, self.max_cells // width)
        self.count = 0
        self.offsets = [] if index else None

    def _line(self):
        line = self.stream.readline(MAX_RECORD_CHARS - self.record_chars + 1)
        self.record_chars += len(line)
        if self.record_chars > MAX_RECORD_CHARS:
            raise DatasetError("record_too_large", f"单条 CSV 记录最多支持 {MAX_RECORD_CHARS:,} 个字符。", 413)
        if "\x00" in line:
            raise DatasetError("invalid_csv", "CSV 包含无效的空字符。")
        return line

    def _record(self):
        self.record_chars = 0
        try:
            return next(self.reader, None)
        except UnicodeDecodeError as exc:
            raise DatasetError("invalid_encoding", "请将 CSV 保存为 UTF-8 或 UTF-8 BOM 编码后重新上传。") from exc
        except csv.Error as exc:
            raise DatasetError("invalid_csv", f"CSV 第 {self.reader.line_num:,} 行附近的格式无效或字段过长。") from exc

    def seek_page(self, offset, count):
        self.stream.seek(offset)
        self.count = count

    def __iter__(self):
        while True:
            checkpoint = None
            if self.offsets is not None and self.count % INDEX_STRIDE == 0:
                checkpoint = self.stream.tell()
            row = self._record()
            while row == []:
                row = self._record()
            if row is None:
                if not self.count:
                    raise DatasetError("empty_dataset", "CSV 需包含至少一条数据记录。")
                break
            if len(row) != len(self.columns):
                raise DatasetError("invalid_row", f"第 {self.reader.line_num:,} 行所处记录的字段数与表头不一致。")
            if self.count >= self.row_limit:
                raise DatasetError(
                    "dataset_too_large",
                    f"此 CSV 有 {len(self.columns):,} 列，最多可导入 {self.row_limit:,} 行"
                    f"（当前上限 {self.max_rows:,} 行、{self.max_cells:,} 个数据单元格）。"
                    "可拆分文件、减少列数或调整服务容量配置。", 413,
                )
            if checkpoint is not None:
                self.offsets.append(checkpoint)
            self.count += 1
            yield row


def parse_csv(raw: bytes, *, max_rows=None, max_cells=None, max_columns=None) -> CsvData:
    with io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig", newline="") as stream:
        reader = CsvReader(stream, max_rows=max_rows, max_cells=max_cells, max_columns=max_columns)
        return CsvData(reader.columns, list(reader))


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


def describe_values(name: str, kind: FieldType, values: pd.Series, row_count: int) -> ColumnStats:
    column = ColumnStats(name=name, type=kind, count=len(values),
                         missing=row_count - len(values), unique=int(values.nunique()))
    if kind in ("integer", "number"):
        column.numeric = describe_numeric(values)
    elif not values.empty:
        frequencies = values.value_counts()
        column.top = str(frequencies.index[0])
        column.frequency = int(frequencies.iloc[0])
    return column


def describe_columns(data: CsvData) -> list[ColumnStats]:
    columns = []
    for i, name in enumerate(data.columns):
        trimmed = pd.Series([row[i].strip() for row in data.rows], dtype="str")
        kind, values = infer_type(trimmed[trimmed.ne("")], data.types.get(name))
        columns.append(describe_values(name, kind, values, len(trimmed)))
    return columns
