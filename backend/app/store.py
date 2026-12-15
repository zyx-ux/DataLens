from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from pydantic import BaseModel, Field

from .csv_analysis import MAX_CELLS, MAX_ROWS, ColumnStats, CsvData, DatasetError, FieldType, describe_columns, parse_csv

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
    sha256: str = ""
    types: dict[str, FieldType] = Field(default_factory=dict)
    source_id: str | None = None
    parent_id: str | None = None


class DatasetPage(BaseModel):
    page: int
    page_size: int
    total: int
    rows: list[list[str]]


def build_summary(
    dataset_id: str, filename: str, raw: bytes, data: CsvData, uploaded_at: datetime | None
) -> DatasetSummary:
    columns = describe_columns(data)
    return DatasetSummary(
        id=dataset_id,
        filename=filename,
        size_bytes=len(raw),
        sha256=sha256(raw).hexdigest(),
        types=data.types,
        row_count=len(data.rows),
        column_count=len(columns),
        missing_cells=sum(column.missing for column in columns),
        uploaded_at=uploaded_at,
        columns=columns,
    )


class DatasetStore:
    def __init__(self, data_dir: Path, max_rows: int = MAX_ROWS, max_cells: int = MAX_CELLS):
        self.max_rows = max_rows
        self.max_cells = max_cells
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
            connection.execute("""
                CREATE TABLE IF NOT EXISTS versions (
                    id TEXT PRIMARY KEY REFERENCES datasets(id),
                    source_id TEXT NOT NULL,
                    record TEXT NOT NULL
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS recipes (
                    name TEXT PRIMARY KEY,
                    steps TEXT NOT NULL
                )
            """)
        self.raw_sample = SAMPLE_FILE.read_bytes()
        self.sample = build_summary(SAMPLE_ID, SAMPLE_FILE.name, self.raw_sample, parse_csv(self.raw_sample), None)

    def parse(self, raw: bytes) -> CsvData:
        return parse_csv(raw, max_rows=self.max_rows, max_cells=self.max_cells)

    def add(self, filename: str, raw: bytes, *, parent: DatasetSummary | None = None,
            types: dict[str, FieldType] | None = None, changes: list[dict] | None = None) -> DatasetSummary:
        dataset_id = uuid4().hex
        uploaded_at = datetime.now(UTC)
        data = self.parse(raw)
        data.types = types or {}
        summary = build_summary(dataset_id, filename, raw, data, uploaded_at)
        if parent:
            summary.source_id = parent.source_id or parent.id
            summary.parent_id = parent.id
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
                if parent:
                    record = {
                        "id": dataset_id, "filename": filename, "source_id": summary.source_id,
                        "parent_id": parent.id, "parent_filename": parent.filename,
                        "created_at": uploaded_at.isoformat(), "changes": changes,
                        "input_sha256": parent.sha256, "output_sha256": summary.sha256,
                    }
                    connection.execute("INSERT INTO versions VALUES (?, ?, ?)",
                                       (dataset_id, summary.source_id, json.dumps(record)))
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
        summary = DatasetSummary.model_validate_json(row[0])
        if not summary.sha256:
            # Recompute legacy float-based summaries without modifying the original database row.
            raw = self.read_bytes(summary)
            return build_summary(summary.id, summary.filename, raw, self.parse(raw), summary.uploaded_at)
        return summary

    def history(self, dataset_id: str) -> list[dict]:
        source_id = self.get(dataset_id).source_id or dataset_id
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute(
                "SELECT record FROM versions WHERE source_id = ? ORDER BY rowid DESC", (source_id,)
            )
            return [json.loads(row[0]) for row in rows]

    def add_recipe(self, name: str, steps: list[dict]) -> dict:
        try:
            with closing(sqlite3.connect(self.database)) as connection, connection:
                connection.execute("INSERT INTO recipes VALUES (?, ?)", (name, json.dumps(steps)))
        except sqlite3.IntegrityError as exc:
            raise DatasetError("duplicate_name", "配置名称已存在，请使用其他名称。", 409) from exc
        return {"name": name, "steps": steps}

    def recipes(self) -> list[dict]:
        with closing(sqlite3.connect(self.database)) as connection:
            rows = connection.execute("SELECT name, steps FROM recipes ORDER BY rowid DESC")
            return [{"name": name, "steps": json.loads(steps)} for name, steps in rows]

    def read_bytes(self, summary: DatasetSummary) -> bytes:
        if summary.id == SAMPLE_ID:
            return self.raw_sample
        try:
            raw = (self.uploads / f"{summary.id}.csv").read_bytes()
        except OSError as exc:
            raise DatasetError("file_unavailable", "无法读取此数据集的本地文件。", 500) from exc
        if summary.sha256 and sha256(raw).hexdigest() != summary.sha256:
            raise DatasetError("checksum_mismatch", "文件校验失败，请核对本地备份。", 409)
        return raw

    def read_data(self, dataset_id: str) -> CsvData:
        """Resolve an existing dataset before reading the unchanged CSV."""
        summary = self.get(dataset_id)
        data = self.parse(self.read_bytes(summary))
        data.types = summary.types.copy()
        return data

    def page(self, dataset_id: str, page: int, page_size: int) -> DatasetPage:
        data = self.read_data(dataset_id)
        start = (page - 1) * page_size
        return DatasetPage(
            page=page, page_size=page_size, total=len(data.rows), rows=data.rows[start : start + page_size]
        )
