"""Validated processing requests and immutable version creation."""

from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from .csv_analysis import MAX_COLUMNS, DatasetError
from .processing import run
from .script import python_script
from .store import DatasetStore, DatasetSummary


class Options(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_max_length=4096)


class FieldStep(Options):
    field: str = Field(min_length=1)


class Missing(FieldStep):
    op: Literal["missing"]
    method: Literal["delete", "constant", "mean", "median", "mode", "forward", "backward", "linear"]
    value: str = ""


class Deduplicate(Options):
    op: Literal["deduplicate"]
    fields: list[str] = Field(default_factory=list, max_length=MAX_COLUMNS)


class Outliers(FieldStep):
    op: Literal["outliers"]
    method: Literal["iqr", "zscore"]
    threshold: float = Field(gt=0, le=1e6, allow_inf_nan=False)
    action: Literal["mark", "delete", "clip"]


class Drop(FieldStep):
    op: Literal["drop"]


class Rename(FieldStep):
    op: Literal["rename"]
    name: str = Field(min_length=1, max_length=128)


class Move(FieldStep):
    op: Literal["move"]
    position: int = Field(ge=1, le=MAX_COLUMNS)


class Convert(FieldStep):
    op: Literal["convert"]
    target: Literal["integer", "number", "boolean", "datetime", "text"]


class Filter(FieldStep):
    op: Literal["filter"]
    kind: Literal["number", "category", "time"]
    comparison: Literal["eq", "ne", "lt", "le", "gt", "ge"]
    value: str


class Scale(FieldStep):
    op: Literal["scale"]
    method: Literal["zscore", "minmax"]


class Encode(FieldStep):
    op: Literal["encode"]
    method: Literal["onehot", "ordinal"]
    order: list[str] = Field(default_factory=list, max_length=MAX_COLUMNS)


Step = Annotated[Missing | Deduplicate | Outliers | Drop | Rename | Move | Convert | Filter | Scale | Encode,
                 Field(discriminator="op")]


class Plan(Options):
    steps: list[Step] = Field(min_length=1, max_length=32)


class Recipe(Plan):
    name: str = Field(min_length=1, max_length=80, pattern=r"^\S[^\x00-\x1f]*$")


class Save(Plan):
    filename: str = Field(min_length=5, max_length=255, pattern=r"^[^/\\\x00-\x1f]+\.csv$")
    preview_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


def process(store: DatasetStore, dataset_id: str, plan: Plan) -> DatasetSummary | dict:
    parent = store.get(dataset_id)
    data, input_hash = store.processing_data(parent)
    parent = parent.model_copy(update={"sha256": input_hash})
    limits = store.capacity
    max_cells = min(limits.max_cells, limits.max_work_cells)
    max_bytes = min(limits.max_upload_bytes, limits.max_work_bytes)
    before = {"columns": data.columns.copy(), "rows": [row.copy() for row in data.rows[:10]]}
    steps = [step.model_dump() for step in plan.steps]
    raw, changes = run(data, steps, max_cells, max_bytes, limits.max_columns)
    if len(data.rows) > limits.max_rows:
        raise DatasetError("dataset_too_large", "派生结果超过当前导入行数上限。", 413)
    digest = sha256(parent.id.encode())
    digest.update(parent.sha256.encode())
    digest.update(Plan(steps=plan.steps).model_dump_json().encode())
    digest.update(raw)
    fingerprint = digest.hexdigest()
    if isinstance(plan, Save):
        if fingerprint != plan.preview_hash:
            raise DatasetError("stale_preview", "参数或输入已变化，请重新预览。", 409)
        types = data.types
        del data  # Release the working table before reparsing the serialized version.
        return store.add(plan.filename, raw, parent=parent, types=types, changes=changes)
    script = python_script(parent, steps, sha256(raw).hexdigest(), parent.row_count, max_cells,
                           max_bytes, limits.max_columns, limits.max_work_cells)
    return {"before": before, "after": {"columns": data.columns, "rows": data.rows[:10]},
            "changes": changes, "preview_hash": fingerprint, "script": script}
