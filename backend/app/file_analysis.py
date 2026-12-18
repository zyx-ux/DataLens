"""Full-dataset diagnostics with disk-backed columns and duplicate keys."""

import sqlite3
from contextlib import closing
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .csv_analysis import CsvData, DatasetError, describe_values, infer_type
from .quality import (
    DUPLICATE_PREVIEW, MAX_HEAT_BINS, DuplicateRow, HeatBin, QualityReport, duplicate_result, field_quality,
)

BATCH_BYTES = 2**20


def column_values(path):
    with path.open("rb") as stream:
        tail = b""
        while block := stream.read(BATCH_BYTES):
            *items, tail = (tail + block).split(b"\0")
            for item in items:
                if item:
                    yield item.decode("utf-8")


def column_statistics(reader, directory: Path, types, *, row_count=None):
    """Transpose bounded batches to scratch files and reuse the exact column algorithms."""
    with TemporaryDirectory(prefix="columns-", dir=directory) as temp:
        paths = [Path(temp) / str(i) for i in range(len(reader.columns))]
        buffers = [bytearray() for _ in paths]
        pending = 0
        missing_rows = 0
        heatmap = []
        step = ceil(row_count / MAX_HEAT_BINS) if row_count else 0
        counts = [0] * len(paths)

        def flush():
            for path, buffer in zip(paths, buffers):
                with path.open("ab") as stream:
                    stream.write(buffer)
                buffer.clear()

        for row in reader:
            missing = False
            for i, (buffer, cell) in enumerate(zip(buffers, row)):
                value = cell.strip()
                # NUL is rejected by the CSV parser, so the delimiter is unambiguous.
                if value:
                    encoded = value.encode("utf-8")
                    buffer.extend(encoded)
                    pending += len(encoded)
                elif step:
                    counts[i] += 1
                    missing = True
                buffer.append(0)
            pending += len(paths)
            if pending >= BATCH_BYTES:
                flush()
                pending = 0
            if step:
                missing_rows += missing
                if reader.count % step == 0 or reader.count == row_count:
                    heatmap.append(HeatBin(start=(reader.count - 1) // step * step + 1,
                                           end=reader.count, missing=counts))
                    counts = [0] * len(paths)
        if pending:
            flush()

        summary, fields = [], []
        for name, path in zip(reader.columns, paths):
            values = pd.Series(list(column_values(path)), dtype="str")
            kind, values = infer_type(values, types.get(name))
            if step:
                fields.append(field_quality(name, kind, values, reader.count, int(values.nunique())))
            else:
                summary.append(describe_values(name, kind, values, reader.count))
    return summary, fields, heatmap, missing_rows


def project_columns(reader, fields):
    if len(fields) != len(set(fields)) or not set(fields).issubset(reader.columns):
        raise DatasetError("invalid_field", "所选字段重复或不存在，请重新选择。", 422)
    positions = [reader.columns.index(name) for name in fields]
    return CsvData(fields, [[row[i] for i in positions] for row in reader])


def duplicate_statistics(reader, fields, directory: Path, *, replay=None):
    """Count exact stripped-text tuples using SQLite pages instead of Python-wide keys."""
    fields = fields or reader.columns
    if len(fields) != len(set(fields)) or not set(fields).issubset(reader.columns):
        raise DatasetError("invalid_field", "所选字段重复或不存在，请重新选择。", 422)
    positions = [reader.columns.index(name) for name in fields]
    with TemporaryDirectory(prefix="duplicates-", dir=directory) as temp:
        with closing(sqlite3.connect(Path(temp) / "counts.sqlite")) as db:
            db.execute("PRAGMA journal_mode=OFF")
            db.execute("PRAGMA cache_size=-16384")
            db.execute("CREATE TABLE counts (key BLOB PRIMARY KEY, first INTEGER, size INTEGER) WITHOUT ROWID")
            batch = []
            pending = 0

            def flush():
                db.executemany(
                    "INSERT INTO counts VALUES (?, ?, 1) ON CONFLICT(key) DO UPDATE SET size=size+1",
                    ((key, number) for number, key in batch),
                )
                batch.clear()

            def row_key(row):
                return "\0".join(row[i].strip() for i in positions).encode("utf-8")

            for row in reader:
                key = row_key(row)
                batch.append((reader.count, key))
                pending += len(key) + 80
                if pending >= BATCH_BYTES:
                    flush()
                    pending = 0
            flush()
            participating, redundant = db.execute(
                "SELECT COALESCE(SUM(size),0), COALESCE(SUM(size-1),0) FROM counts WHERE size > 1"
            ).fetchone()
            preview = []
            if replay and participating:
                first = db.execute("SELECT MIN(first) FROM counts WHERE size > 1").fetchone()[0]
                with replay(first - 1) as rows:
                    for row in rows:
                        match = db.execute("SELECT first, size FROM counts WHERE key=? AND size > 1",
                                           (row_key(row),)).fetchone()
                        if match:
                            preview.append(DuplicateRow(row_number=rows.count, first_row=match[0],
                                                        group_size=match[1], values=row))
                            if len(preview) == min(DUPLICATE_PREVIEW, participating):
                                break
            return duplicate_result(fields, reader.count, participating, redundant, preview)


def file_quality(reader, next_reader, summary, directory):
    _, fields, heatmap, missing_rows = column_statistics(
        reader, directory, summary.types, row_count=summary.row_count,
    )
    with next_reader() as rows:
        duplicates = duplicate_statistics(rows, [], directory)
    return QualityReport(
        row_count=summary.row_count, column_count=summary.column_count,
        missing_cells=summary.missing_cells,
        missing_rate=summary.missing_cells / (summary.row_count * summary.column_count),
        missing_rows=missing_rows, duplicate_rows=duplicates.duplicate_rows,
        redundant_rows=duplicates.redundant_rows,
        outlier_count=sum(field.outlier_count for field in fields),
        constant_fields=sum(field.constant for field in fields), fields=fields, heatmap=heatmap,
    )
