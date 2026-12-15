import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel

from .csv_analysis import ColumnStats, CsvData, DatasetError, describe_columns, parse_csv

SAMPLE_ID = "sample"
SAMPLE_FILE = Path(__file__).with_name("sample") / "penguins_sample.csv"


class DatasetItem(BaseModel):
    id: str
    filename: str
    size_bytes: int
    row_count: int
    column_count: int
    uploaded_at: datetime | None


class DatasetSummary(DatasetItem):
    missing_cells: int
    columns: list[ColumnStats]


class DatasetPage(BaseModel):
    page: int
    page_size: int
    total: int
    rows: list[list[str]]


def build_summary(
    dataset_id: str, filename: str, size: int, data: CsvData, uploaded_at: datetime | None
) -> DatasetSummary:
    columns = describe_columns(data)
    return DatasetSummary(
        id=dataset_id,
        filename=filename,
        size_bytes=size,
        row_count=len(data.rows),
        column_count=len(columns),
        missing_cells=sum(column.missing for column in columns),
        uploaded_at=uploaded_at,
        columns=columns,
    )


class DatasetStore:
    def __init__(self, data_dir: Path):
        self.database = data_dir / "datasets.sqlite3"
        self.uploads = data_dir / "uploads"
        self.uploads.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.database)) as connection, connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS datasets (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL,
                    size_bytes INTEGER NOT NULL,
                    row_count INTEGER NOT NULL,
                    column_count INTEGER NOT NULL,
                    uploaded_at TEXT NOT NULL,
                    summary TEXT NOT NULL
                )
                """
            )
        raw_sample = SAMPLE_FILE.read_bytes()
        self.sample_data = parse_csv(raw_sample)
        self.sample = build_summary(SAMPLE_ID, SAMPLE_FILE.name, len(raw_sample), self.sample_data, None)

    def add(self, filename: str, raw: bytes) -> DatasetSummary:
        dataset_id = uuid4().hex
        uploaded_at = datetime.now(UTC)
        summary = build_summary(dataset_id, filename, len(raw), parse_csv(raw), uploaded_at)
        path = self.uploads / f"{dataset_id}.csv"
        output = path.open("xb")
        try:
            with output:
                output.write(raw)
            with closing(sqlite3.connect(self.database)) as connection, connection:
                connection.execute(
                    "INSERT INTO datasets VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        dataset_id, filename, len(raw), summary.row_count, summary.column_count,
                        uploaded_at.isoformat(), summary.model_dump_json(),
                    ),
                )
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return summary

    def list(self) -> list[DatasetItem]:
        with closing(sqlite3.connect(self.database)) as connection:
            connection.row_factory = sqlite3.Row
            rows = connection.execute(
                """
                SELECT id, filename, size_bytes, row_count, column_count, uploaded_at
                FROM datasets ORDER BY uploaded_at DESC, id DESC
                """
            ).fetchall()
        return [*(DatasetItem.model_validate(dict(row)) for row in rows), self.sample]

    def get(self, dataset_id: str) -> DatasetSummary:
        if dataset_id == SAMPLE_ID:
            return self.sample
        with closing(sqlite3.connect(self.database)) as connection:
            row = connection.execute(
                "SELECT summary FROM datasets WHERE id = ?", (dataset_id,)
            ).fetchone()
        if row is None:
            raise DatasetError("dataset_not_found", "找不到此数据集。", 404)
        return DatasetSummary.model_validate(json.loads(row[0]))

    def read_data(self, dataset_id: str) -> CsvData:
        """Resolve an existing dataset before reading the unchanged CSV."""
        if dataset_id == SAMPLE_ID:
            return self.sample_data
        summary = self.get(dataset_id)
        try:
            raw = (self.uploads / f"{summary.id}.csv").read_bytes()
        except OSError as exc:
            raise DatasetError("file_unavailable", "无法读取此数据集的本地文件。", 500) from exc
        return parse_csv(raw)

    def page(self, dataset_id: str, page: int, page_size: int) -> DatasetPage:
        data = self.read_data(dataset_id)
        start = (page - 1) * page_size
        return DatasetPage(
            page=page, page_size=page_size, total=len(data.rows), rows=data.rows[start : start + page_size]
        )
