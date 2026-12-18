from __future__ import annotations

import io
import json
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from hashlib import file_digest, sha256
from itertools import islice
from pathlib import Path
from threading import RLock
from uuid import uuid4

from pydantic import BaseModel, Field

from .capacity import Capacity
from .csv_analysis import (
    INDEX_STRIDE, ColumnStats, CsvData, CsvReader, DatasetError, FieldType, describe_columns, parse_csv,
)
from .file_analysis import column_statistics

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
    truncated_cells: int = 0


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
    def __init__(self, data_dir: Path, capacity: Capacity):
        self.capacity = capacity
        self.workspace = data_dir / "scratch"
        self.workspace.mkdir(parents=True, exist_ok=True)
        self.analysis_lock = RLock()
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
            connection.execute("""
                CREATE TABLE IF NOT EXISTS csv_pages (
                    id TEXT PRIMARY KEY REFERENCES datasets(id),
                    checksum TEXT NOT NULL,
                    offsets TEXT NOT NULL
                )
            """)
        sample = SAMPLE_FILE.read_bytes()
        self.sample = build_summary(SAMPLE_ID, SAMPLE_FILE.name, sample, parse_csv(sample), None)

    def upload_path(self) -> Path:
        return self.uploads / f".{uuid4().hex}.part"

    def add(self, filename: str, raw: bytes, *, parent: DatasetSummary | None = None,
            types: dict[str, FieldType] | None = None, changes: list[dict] | None = None) -> DatasetSummary:
        path = self.upload_path()
        try:
            with path.open("xb") as stream:
                stream.write(raw)
            return self.add_file(filename, path, len(raw), sha256(raw).hexdigest(),
                                 parent=parent, types=types, changes=changes)
        finally:
            path.unlink(missing_ok=True)

    def add_file(self, filename, pending, size, digest, *, parent=None, types=None, changes=None):
        dataset_id = uuid4().hex
        uploaded_at = datetime.now(UTC)
        types = types or {}
        with pending.open(encoding="utf-8-sig", newline="") as stream:
            reader = CsvReader(stream, max_rows=self.capacity.max_rows, max_cells=self.capacity.max_cells,
                               max_columns=self.capacity.max_columns, index=True)
            columns, _, _, _ = column_statistics(reader, self.workspace, types)
        summary = DatasetSummary(
            id=dataset_id, filename=filename, size_bytes=size, sha256=digest, types=types, uploaded_at=uploaded_at,
            row_count=reader.count, column_count=len(columns), columns=columns,
            missing_cells=sum(column.missing for column in columns),
        )
        if parent:
            summary.source_id = parent.source_id or parent.id
            summary.parent_id = parent.id
        path = self.uploads / f"{dataset_id}.csv"
        pending.rename(path)
        try:
            with closing(sqlite3.connect(self.database)) as connection, connection:
                connection.execute(
                    "INSERT INTO datasets VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (
                        dataset_id, filename, size, summary.row_count, summary.column_count,
                        uploaded_at.isoformat(), summary.model_dump_json(),
                    ),
                )
                connection.execute("INSERT INTO csv_pages VALUES (?, ?, ?)",
                                   (dataset_id, digest, json.dumps(reader.offsets)))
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
            with self.analysis_lock:
                stream, digest = self.open_verified(summary)
                with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
                    reader = CsvReader(text)
                    columns, _, _, _ = column_statistics(reader, self.workspace, summary.types)
            return summary.model_copy(update={
                "sha256": digest, "row_count": reader.count, "column_count": len(columns),
                "columns": columns, "missing_cells": sum(c.missing for c in columns),
            })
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

    def open_verified(self, summary: DatasetSummary):
        path = SAMPLE_FILE if summary.id == SAMPLE_ID else self.uploads / f"{summary.id}.csv"
        try:
            stream = path.open("rb")
        except OSError as exc:
            raise DatasetError("file_unavailable", "无法读取此数据集的本地文件。", 500) from exc
        try:
            actual_hash = file_digest(stream, "sha256").hexdigest()
            if summary.sha256 and actual_hash != summary.sha256:
                raise DatasetError("checksum_mismatch", "文件校验失败，请核对本地备份。", 409)
            stream.seek(0)
            return stream, actual_hash
        except OSError as exc:
            stream.close()
            raise DatasetError("file_unavailable", "无法读取此数据集的本地文件。", 500) from exc
        except BaseException:
            stream.close()
            raise

    @contextmanager
    def open_csv(self, summary):
        stream, _ = self.open_verified(summary)
        with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            yield CsvReader(text)

    def seek_reader(self, summary, reader, start):
        with closing(sqlite3.connect(self.database)) as connection:
            entry = connection.execute(
                "SELECT offsets FROM csv_pages WHERE id=? AND checksum=?", (summary.id, summary.sha256)
            ).fetchone()
        if entry:
            checkpoint = start // INDEX_STRIDE
            reader.seek_page(json.loads(entry[0])[checkpoint], checkpoint * INDEX_STRIDE)
        for _ in islice(reader, start - reader.count):
            pass

    @contextmanager
    def open_at_row(self, summary, start):
        with self.open_csv(summary) as reader:
            self.seek_reader(summary, reader, start)
            yield reader

    def processing_data(self, summary):
        self.capacity.check_processing(summary)
        stream, digest = self.open_verified(summary)
        with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            reader = CsvReader(text, max_cells=self.capacity.max_work_cells)
            return CsvData(reader.columns, list(reader), summary.types.copy()), digest

    def page(self, dataset_id: str, page: int, page_size: int, max_cell_chars: int | None = None) -> DatasetPage:
        summary = self.get(dataset_id)
        start = (page - 1) * page_size
        rows = []
        truncated = 0
        if start < summary.row_count:
            with self.open_at_row(summary, start) as reader:
                for row in islice(reader, page_size):
                    if max_cell_chars is not None:
                        for i, cell in enumerate(row):
                            if len(cell) > max_cell_chars:
                                row[i] = cell[:max_cell_chars] + "…"
                                truncated += 1
                    rows.append(row)
        else:
            with self.open_csv(summary):
                pass
        return DatasetPage(page=page, page_size=page_size, total=summary.row_count, rows=rows,
                           truncated_cells=truncated)
