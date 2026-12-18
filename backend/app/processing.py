"""Transform an isolated CSV copy. The same functions run in downloaded scripts."""

import csv
import io
import operator
import re
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from statistics import mean, median

import pandas as pd

from .csv_analysis import MAX_COLUMNS, NUMBER, CsvData, DatasetError, infer_type, safe_number, scaled_values
from .quality import _numeric

MAX_CATEGORIES = 128


def invalid(message: str):
    raise DatasetError("invalid_operation", message, 422)


def decimal_value(text: str) -> Decimal:
    if not NUMBER.fullmatch(text):
        invalid("需要十进制数值。请检查非数值或带前导零的标识。")
    try:
        return Decimal(text)
    except InvalidOperation:
        invalid("数值超出十进制解析范围。")


def timestamp(text: str) -> datetime:
    if not re.fullmatch(r"\d{4}-\d\d-\d\d(?:[T ]\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-]\d\d:[0-5]\d)?)?", text):
        invalid("请输入 ISO 日期或日期时间，秒的小数部分最多 6 位。")
    try:
        stamp = datetime.fromisoformat(text)
        return stamp.astimezone(UTC) if stamp.tzinfo else stamp.replace(tzinfo=UTC)
    except (ValueError, OverflowError):
        invalid("日期或时区超出有效范围。")


def convert(text: str, target: str) -> str:
    if not text.strip() or target == "text":
        return text
    value = text.strip()
    if target == "datetime":
        return timestamp(value).isoformat()
    if target == "boolean":
        boolean = {"1": "true", "0": "false", "true": "true", "false": "false"}
        if value.casefold() not in boolean:
            invalid("布尔值仅接受 true、false、1 或 0。")
        return boolean[value.casefold()]
    number = decimal_value(value)
    if not safe_number(value):
        invalid("转换可能损失数值精度，请保留为文本。")
    if target == "integer":
        if number != number.to_integral_value() or number.copy_abs() >= 2**64:
            invalid("需要可精确表示的整数，禁止截去小数。")
        return str(int(number))
    return str(float(number))


def measurements(values: list[str]) -> pd.Series:
    column = pd.Series(values, dtype="str")
    kind, numbers = infer_type(column[column.ne("")])
    if kind not in ("integer", "number"):
        invalid("需要有效数值。全缺失、混合类型或可能损失精度的字段无法计算。")
    return numbers


def render_number(number: float | Decimal) -> str:
    text = str(float(number))
    if not safe_number(text):
        invalid("计算结果超出安全数值范围。")
    if isinstance(number, Decimal):
        if number and not float(number):
            invalid("结果下溢，无法保留非零数值。")
        if number.copy_abs() >= 2**53 and Decimal(text) != number:
            invalid("计算结果可能损失整数精度。")
    return text


def fit_fill(values: list[str], method: str) -> str:
    if method == "mode":
        counts = Counter(value for value in values if value)
        if not counts:
            invalid("全缺失字段没有众数。")
        return counts.most_common(1)[0][0]
    measurements(values)
    numbers = [Decimal(value) for value in values if value]
    result = mean(numbers) if method == "mean" else median(numbers)
    return render_number(result)


def directional_fill(values: list[str], method: str) -> dict[int, str]:
    indices = range(len(values))
    result = {}
    last = ""
    for index in reversed(indices) if method == "backward" else indices:
        if values[index]:
            last = values[index]
        elif last:
            result[index] = last
    return result


def interpolate(values: list[str]) -> dict[int, str]:
    measurements(values)
    previous = None
    result = {}
    for right, value in enumerate(values):
        if not value:
            continue
        if previous is not None and right > previous + 1:
            start, end = Decimal(values[previous]), Decimal(value)
            for index in range(previous + 1, right):
                result[index] = render_number(
                    (start * (right - index) + end * (index - previous)) / (right - previous)
                )
        previous = right
    return result


def fill_missing(values: list[str], step: dict) -> dict[int, str]:
    method = step["method"]
    if method in ("forward", "backward"):
        return directional_fill(values, method)
    if method == "linear":
        return interpolate(values)
    value = step["value"] if method == "constant" else fit_fill(values, method)
    if not value or not value.strip() or "\x00" in value:
        invalid("请填写有效的非空常数。")
    return {index: value for index, text in enumerate(values) if not text}


def fit_scale(numbers: pd.Series, method: str) -> tuple[float, float, float, float]:
    scaled, factor = scaled_values(numbers)
    if method == "minmax":
        return factor, float(scaled.min()), 0.0, float(scaled.max() - scaled.min())
    center = float(scaled[0])
    deviations = scaled - center
    return factor, center, float(deviations.mean()), float(deviations.std(ddof=0))


def transform_scale(numbers: pd.Series, fitted: tuple[float, float, float, float]) -> dict[int, str]:
    factor, center, offset, spread = fitted
    if not spread:
        invalid("常量字段的极差或标准差为零，无法缩放。")
    result = (numbers / factor - center - offset) / spread
    if result.nunique() < numbers.nunique():
        invalid("缩放会合并不同观测值，请检查数值精度。")
    return {i: render_number(x) for i, x in result.items()}


def fit_categories(values: list[str], order: list[str]) -> list[str]:
    categories = set()
    for value in values:
        if value:
            categories.add(value)
            if len(categories) > MAX_CATEGORIES or len(value) > 256:
                invalid("编码最多支持 128 个类别，每个类别最多 256 字符。")
    if not categories:
        invalid("全缺失字段无法编码。")
    if order and (len(order) != len(categories) or set(order) != categories):
        invalid("顺序必须恰好列出所有有效类别各一次。")
    return order or sorted(categories)


def encode(data: CsvData, index: int, values: list[str], step: dict, max_cells: int, max_columns: int) -> int:
    categories = step["order"]
    name = data.columns[index]
    data.types.pop(name, None)
    if step["method"] == "ordinal":
        mapping = {key: str(i) for i, key in enumerate(categories)}
        for row, value in zip(data.rows, values):
            row[index] = mapping.get(value, "")
    else:
        names = [f"{name}={value}" for value in categories]
        width = len(data.columns) - 1 + len(names)
        if width > max_columns or width * len(values) > max_cells:
            invalid("One-Hot 展开将超过字段或单元格上限。")
        for new in names:
            check_name(data, new)
        data.columns[index:index + 1] = names
        for row, value in zip(data.rows, values):
            row[index:index + 1] = [("1" if value == key else "0") if value else "" for key in categories]
    return sum(bool(value) for value in values)


def check_name(data: CsvData, name: str):
    if len(name) > 4096 or not name.strip() or name != name.strip() or "\x00" in name or name in data.columns:
        invalid("新字段名必须唯一、非空且首尾无空白。")


def outliers(data: CsvData, index: int, values: list[str], step: dict) -> int:
    numbers = measurements(values)
    stats = _numeric(numbers, step["method"], step["threshold"])
    flagged = set(numbers.index[stats.flagged])
    action = step["action"]
    if action == "delete":
        data.rows = [row for i, row in enumerate(data.rows) if i not in flagged]
    elif action == "mark":
        name = data.columns[index] + "_outlier"
        check_name(data, name)
        data.columns.append(name)
        for i, row in enumerate(data.rows):
            row.append(str(i in flagged).lower() if values[i] else "")
    else:
        for pos, i in enumerate(numbers.index):
            if i in flagged:
                bound = stats.lower if stats.below[pos] else stats.upper
                if bound is None or bound == numbers.iloc[pos]:
                    invalid("边界无法精确区分，请改用标记。")
                data.rows[i][index] = render_number(bound)
        if flagged:
            data.types.pop(data.columns[index], None)
    return len(flagged)


def filter_rows(data: CsvData, values: list[str], step: dict):
    parse = {"number": decimal_value, "category": str, "time": timestamp}[step["kind"]]
    compare = {"eq": operator.eq, "ne": operator.ne, "lt": operator.lt, "le": operator.le,
               "gt": operator.gt, "ge": operator.ge}[step["comparison"]]
    if step["kind"] == "category" and compare not in (operator.eq, operator.ne):
        invalid("类别仅支持等于或不等于。")
    if not step["value"].strip():
        invalid("筛选条件不能为空。")
    target = parse(step["value"].strip())
    data.rows = [row for row, text in zip(data.rows, values) if text and compare(parse(text), target)]


def apply_step(data: CsvData, step: dict, max_cells: int, max_bytes: int, max_columns: int) -> int:
    op = step["op"]
    count = len(data.rows)
    if op == "deduplicate":
        fields = step["fields"] or data.columns
        if len(set(fields)) != len(fields) or not set(fields).issubset(data.columns):
            invalid("去重字段重复或不存在。")
        positions = [data.columns.index(name) for name in fields]
        first = {}
        for row in data.rows:
            first.setdefault(tuple(row[i].strip() for i in positions), row)
        data.rows = list(first.values())
        return count - len(data.rows)

    name = step["field"]
    if name not in data.columns:
        invalid(f"字段「{name}」不存在，请检查上一步的输出。")
    index = data.columns.index(name)
    if op == "drop":
        if len(data.columns) == 1:
            invalid("至少保留一个字段。")
        data.columns.pop(index)
        data.types.pop(name, None)
        for row in data.rows:
            row.pop(index)
        return count
    if op == "rename":
        new = step["name"]
        check_name(data, new)
        data.columns[index] = new
        if name in data.types:
            data.types[new] = data.types.pop(name)
        return count
    if op == "move":
        position = step["position"] - 1
        if not 0 <= position < len(data.columns):
            invalid("目标位置超出字段范围。")
        data.columns.insert(position, data.columns.pop(index))
        for row in data.rows:
            row.insert(position, row.pop(index))
        return count if position != index else 0
    if op == "convert":
        for i, row in enumerate(data.rows, 1):
            try:
                row[index] = convert(row[index], step["target"])
            except DatasetError as error:
                invalid(f"第 {i} 条记录转换失败。{error}")
        data.types[name] = step["target"]
        return count

    values = [row[index].strip() for row in data.rows]
    if op == "encode":
        step["order"] = fit_categories(values, step["order"])
        return encode(data, index, values, step, max_cells, max_columns)
    if op == "scale":
        numbers = measurements(values)
        replacements = transform_scale(numbers, fit_scale(numbers, step["method"]))
        for i, value in replacements.items():
            data.rows[i][index] = value
        data.types[name] = "number"
        return len(replacements)
    if op == "filter":
        filter_rows(data, values, step)
        return count - len(data.rows)
    if op == "outliers":
        if step["action"] == "mark":
            width = len(data.columns) + 1
            if width > max_columns or width * count > max_cells:
                invalid("异常标记将超过字段或单元格上限。")
        return outliers(data, index, values, step)
    if op == "missing":
        if step["method"] == "delete":
            data.rows = [row for row, value in zip(data.rows, values) if value]
            return count - len(data.rows)
        replacements = fill_missing(values, step)
        # Bound repeated long values before they can be copied by a later step.
        if sum(len(value) for value in replacements.values()) > max_bytes:
            invalid("填充结果超出字节上限。")
        for i, value in replacements.items():
            data.rows[i][index] = value
        if replacements and data.types.get(name) != "text":
            data.types.pop(name, None)
        return len(replacements)
    invalid("未知处理方法。")


def metrics(data: CsvData) -> dict:
    return {"rows": len(data.rows), "columns": len(data.columns),
            "missing": sum(not cell.strip() for row in data.rows for cell in row)}


def run(data: CsvData, steps: list[dict], max_cells: int, max_bytes: int,
        max_columns: int = MAX_COLUMNS) -> tuple[bytes, list[dict]]:
    changes = []
    before = metrics(data)
    for number, step in enumerate(steps, 1):
        try:
            step = step.copy()
            affected = apply_step(data, step, max_cells, max_bytes, max_columns)
            if not data.rows:
                invalid("结果为空，请调整条件，至少保留一条记录。")
            if len(data.columns) > max_columns or len(data.columns) * len(data.rows) > max_cells:
                invalid("结果超出字段或单元格上限。")
            after = metrics(data)
            changes.append({"step": step, "before": before, "after": after, "affected": affected})
            before = after
        except DatasetError as error:
            invalid(f"第 {number} 步 · {error}")
    output = io.BytesIO()
    writer = csv.writer(io.TextIOWrapper(output, encoding="utf-8", newline="", write_through=True))
    writer.writerow(data.columns)
    for row in data.rows:
        writer.writerow(row)
        if output.tell() > max_bytes:
            raise DatasetError("result_too_large", "派生 CSV 超出字节上限。", 413)
    return output.getvalue(), changes
