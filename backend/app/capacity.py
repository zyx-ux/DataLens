"""Resource limits for the local CSV workspace."""

import os
from dataclasses import dataclass, fields

from .csv_analysis import MAX_CELLS, MAX_COLUMNS, MAX_ROWS, DatasetError

MIB = 2**20
MAX_UPLOAD_BYTES = 200 * MIB


@dataclass(frozen=True)
class Capacity:
    max_upload_bytes: int = MAX_UPLOAD_BYTES
    max_rows: int = MAX_ROWS
    max_columns: int = MAX_COLUMNS
    max_cells: int = MAX_CELLS
    max_work_bytes: int = 64 * MIB
    max_work_cells: int = 10_000_000

    @classmethod
    def from_env(cls, **overrides):
        ceilings = cls(max_work_bytes=MAX_UPLOAD_BYTES, max_work_cells=MAX_CELLS)
        values = {}
        for item in fields(cls):
            key = f"DATALENS_{item.name.upper()}"
            value = overrides.get(item.name)
            if value is None:
                value = os.getenv(key, str(item.default))
            try:
                value = int(value)
            except (ValueError, TypeError) as exc:
                raise ValueError(f"{key} must be a positive integer") from exc
            if not 1 <= value <= getattr(ceilings, item.name):
                raise ValueError(f"{key} must be between 1 and {getattr(ceilings, item.name)}")
            values[item.name] = value
        return cls(**values)

    def check_processing(self, dataset):
        if dataset.size_bytes > self.max_work_bytes or dataset.row_count * dataset.column_count > self.max_work_cells:
            raise DatasetError(
                "processing_budget_exceeded",
                f"此数据集超过预处理预算（{self.max_work_cells:,} 个单元格、"
                f"{self.max_work_bytes / MIB:g} MiB）。仍可预览、分析和导出原件。"
                "请先在外部按研究需要拆分数据，或在内存充足时调整预处理预算。", 413,
            )
