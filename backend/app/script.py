"""Package the actual CSV parser and transformations into a standalone Python file."""

import inspect
from functools import cache

from . import __version__, csv_analysis, processing, quality
from .store import DatasetSummary


@cache
def runtime_source() -> str:
    # Only local imports are omitted. Their definitions are bundled ahead of the engine.
    engine = "\n".join(line for line in inspect.getsource(processing).splitlines()
                       if not line.startswith("from ."))
    return "\n\n".join((
        inspect.getsource(csv_analysis),
        "from math import sqrt\nMethod = Literal['iqr', 'zscore']",
        inspect.getsource(quality._NumericAnalysis),
        inspect.getsource(quality._numeric),
        engine,
    ))


def python_script(parent: DatasetSummary, steps: list[dict], output_hash: str,
                  max_rows: int, max_cells: int, max_bytes: int, max_columns: int, input_cells: int) -> str:
    return f'''"""DataLens {__version__} · Python 3.12
pip install pandas==3.0.1 numpy==2.4.2 pydantic
python process.py input.csv output.csv
输入为预览所用的父版本。输出路径须为新文件。
统计量在当前数据上拟合。预测研究请先划分数据，防止数据泄漏。
后向填充和线性插值会使用未来信息。
"""
import argparse
import sys
from hashlib import file_digest, sha256
from pathlib import Path

STEPS = {steps!r}
INPUT_SHA256 = {parent.sha256!r}
OUTPUT_SHA256 = {output_hash!r}

{runtime_source()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    with args.source.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != INPUT_SHA256:
            raise SystemExit("输入文件与父版本校验值不一致")
        source.seek(0)
        with io.TextIOWrapper(source, encoding="utf-8-sig", newline="") as text:
            reader = CsvReader(text, max_rows={max_rows}, max_cells={input_cells})
            data = CsvData(reader.columns, list(reader))
    data.types = {parent.types!r}
    output, changes = run(data, STEPS, max_cells={max_cells}, max_bytes={max_bytes}, max_columns={max_columns})
    if sha256(output).hexdigest() != OUTPUT_SHA256:
        raise SystemExit("结果校验失败，请核对运行环境")
    with args.destination.open("xb") as target:
        target.write(output)
    # Escape only characters the output stream cannot represent.
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    summary = str(changes).encode(encoding, errors="backslashreplace").decode(encoding)
    print(summary)
    print("SHA-256", OUTPUT_SHA256)


if __name__ == "__main__":
    main()
'''
