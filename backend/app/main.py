import os
from contextlib import asynccontextmanager
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .capacity import Capacity
from .csv_analysis import MAX_ROWS, DatasetError
from .file_analysis import duplicate_statistics, file_quality, project_columns
from .preprocess import Plan, Recipe, Save, process
from .quality import (
    DuplicateReport, DuplicateRequest, OutlierReport, OutlierRequest, QualityReport,
    analyze_outliers,
)
from .store import DatasetItem, DatasetPage, DatasetStore, DatasetSummary
from .time_quality import TimeReport, TimeRequest, analyze_time

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def create_app(data_dir: Path | None = None, max_upload_bytes: int | None = None, *,
               max_rows: int | None = None, max_cells: int | None = None, max_columns: int | None = None,
               max_work_cells: int | None = None, max_work_bytes: int | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        resolved_dir = data_dir or Path(os.environ.get("DATALENS_DATA_DIR") or DEFAULT_DATA_DIR)
        limits = Capacity.from_env(max_upload_bytes=max_upload_bytes, max_rows=max_rows, max_cells=max_cells,
                                   max_columns=max_columns, max_work_cells=max_work_cells, max_work_bytes=max_work_bytes)
        application.state.datasets = DatasetStore(resolved_dir, limits)
        yield

    application = FastAPI(title="DataLens", version=__version__, lifespan=lifespan)
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"]
    )

    @application.exception_handler(DatasetError)
    async def dataset_error(_request: Request, error: DatasetError):
        return JSONResponse(status_code=error.status, content={"code": error.code, "message": str(error)})

    @application.exception_handler(OSError)
    async def storage_error(_request: Request, _error: OSError):
        return JSONResponse(status_code=507, content={
            "code": "storage_unavailable", "message": "无法读写分析临时文件，请检查数据目录权限和可用磁盘空间。",
        })

    @application.exception_handler(RequestValidationError)
    async def parameter_error(request: Request, error: RequestValidationError):
        if any(issue["loc"][0:1] == ("body",) for issue in error.errors()):
            return JSONResponse(status_code=422, content={
                "code": "invalid_parameters", "message": "分析参数无效，请检查字段、方法和数值范围。",
            })
        return await request_validation_exception_handler(request, error)

    @application.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/config")
    def config(request: Request) -> dict[str, int]:
        return asdict(request.app.state.datasets.capacity)

    @application.get("/api/datasets")
    def datasets(request: Request) -> list[DatasetItem]:
        return request.app.state.datasets.list()

    @application.get("/api/recipes")
    def recipes(request: Request) -> list[Recipe]:
        return request.app.state.datasets.recipes()

    @application.post("/api/recipes", status_code=201)
    def save_recipe(request: Request, recipe: Recipe) -> Recipe:
        return request.app.state.datasets.add_recipe(recipe.name.strip(), [s.model_dump() for s in recipe.steps])

    @application.post(
        "/api/datasets",
        status_code=201,
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {"text/csv": {"schema": {"type": "string", "format": "binary"}}},
            }
        },
    )
    async def upload(request: Request, filename: Annotated[str, Query(min_length=1, max_length=255)]) -> DatasetSummary:
        name = filename.replace("\\", "/").rsplit("/", 1)[-1].strip()
        if not name.casefold().endswith(".csv") or len(name) <= 4 or any(ord(char) < 32 for char in name):
            raise DatasetError("invalid_filename", "请选择扩展名为 .csv 的文件。")
        media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
        if media_type not in {"text/csv", "application/octet-stream"}:
            raise DatasetError("unsupported_media_type", "请求体须为 CSV 文件的原始字节。", 415)

        store: DatasetStore = request.app.state.datasets
        limit = store.capacity.max_upload_bytes

        def file_too_large() -> DatasetError:
            limit_mib = limit / 1024**2
            return DatasetError("file_too_large", f"文件大小超过 {limit_mib:g} MiB 上限。", 413)

        length = request.headers.get("content-length", "")
        if length.isdecimal() and int(length) > limit:
            raise file_too_large()
        pending = store.upload_path()
        digest, size = sha256(), 0

        def finish():
            with store.analysis_lock:
                return store.add_file(name, pending, size, digest.hexdigest())

        try:
            with pending.open("xb") as stream:
                async for chunk in request.stream():
                    size += len(chunk)
                    if size > limit:
                        raise file_too_large()
                    await run_in_threadpool(stream.write, chunk)
                    digest.update(chunk)
            return await run_in_threadpool(finish)
        finally:
            pending.unlink(missing_ok=True)

    @application.get("/api/datasets/{dataset_id}")
    def summary(request: Request, dataset_id: str) -> DatasetSummary:
        return request.app.state.datasets.get(dataset_id)

    @application.get("/api/datasets/{dataset_id}/rows")
    def preview(
        request: Request,
        dataset_id: str,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 10,
        max_cell_chars: Annotated[int | None, Query(ge=1, le=4096)] = None,
    ) -> DatasetPage:
        if page > MAX_ROWS:
            raise DatasetError("invalid_page", "页码超出上限。", 422)
        return request.app.state.datasets.page(dataset_id, page, page_size, max_cell_chars)

    @application.post("/api/datasets/{dataset_id}/preview")
    def process_preview(request: Request, dataset_id: str, plan: Plan) -> dict:
        store = request.app.state.datasets
        with store.analysis_lock:
            return process(store, dataset_id, plan)

    @application.post("/api/datasets/{dataset_id}/versions", status_code=201)
    def save_version(request: Request, dataset_id: str, plan: Save) -> DatasetSummary:
        store = request.app.state.datasets
        with store.analysis_lock:
            return process(store, dataset_id, plan)

    @application.get("/api/datasets/{dataset_id}/versions")
    def history(request: Request, dataset_id: str) -> list[dict]:
        return request.app.state.datasets.history(dataset_id)

    @application.get("/api/datasets/{dataset_id}/csv")
    def export_csv(request: Request, dataset_id: str) -> StreamingResponse:
        store = request.app.state.datasets
        summary = store.get(dataset_id)
        stream, _ = store.open_verified(summary)

        def chunks():
            with stream:
                yield from iter(lambda: stream.read(1024**2), b"")

        return StreamingResponse(chunks(), media_type="text/csv", background=BackgroundTask(stream.close), headers={
            "Content-Disposition": f"attachment; filename=\"{summary.id}.csv\"; filename*=UTF-8''{quote(summary.filename, safe='')}",
            "Content-Length": str(summary.size_bytes),
            "X-Content-Type-Options": "nosniff",
        })

    @application.get("/api/datasets/{dataset_id}/quality")
    def quality(request: Request, dataset_id: str) -> QualityReport:
        store = request.app.state.datasets
        with store.analysis_lock:
            summary = store.get(dataset_id)
            with store.open_csv(summary) as rows:
                return file_quality(rows, lambda: store.open_csv(summary), summary, store.workspace)

    @application.post("/api/datasets/{dataset_id}/quality/duplicates")
    def duplicates(request: Request, dataset_id: str, options: DuplicateRequest) -> DuplicateReport:
        store = request.app.state.datasets
        with store.analysis_lock:
            summary = store.get(dataset_id)
            with store.open_csv(summary) as rows:
                return duplicate_statistics(rows, options.fields, store.workspace,
                                            replay=lambda start: store.open_at_row(summary, start))

    @application.post("/api/datasets/{dataset_id}/quality/outliers")
    def outliers(request: Request, dataset_id: str, options: OutlierRequest) -> OutlierReport:
        store = request.app.state.datasets
        with store.analysis_lock:
            summary = store.get(dataset_id)
            with store.open_csv(summary) as rows:
                data = project_columns(rows, [options.field])
                data.types = summary.types
                return analyze_outliers(data, options)

    @application.post("/api/datasets/{dataset_id}/quality/time")
    def time_quality(request: Request, dataset_id: str, options: TimeRequest) -> TimeReport:
        store = request.app.state.datasets
        fields = list(dict.fromkeys(field for field in (options.field, options.group_field) if field is not None))
        with store.analysis_lock, store.open_csv(store.get(dataset_id)) as rows:
            return analyze_time(project_columns(rows, fields), options)

    return application


app = create_app()
