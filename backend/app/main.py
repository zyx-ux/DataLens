import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from fastapi import FastAPI, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .csv_analysis import MAX_CELLS, MAX_ROWS, DatasetError
from .preprocess import Plan, Recipe, Save, process
from .quality import (
    DuplicateReport, DuplicateRequest, OutlierReport, OutlierRequest, QualityReport,
    analyze_duplicates, analyze_outliers, quality_report,
)
from .store import DatasetItem, DatasetPage, DatasetStore, DatasetSummary
from .time_quality import TimeReport, TimeRequest, analyze_time

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
DEFAULT_DATA_DIR = Path(__file__).resolve().parents[1] / "data"


def create_app(data_dir: Path | None = None, max_upload_bytes: int = MAX_UPLOAD_BYTES,
               *, max_rows: int = MAX_ROWS, max_cells: int = MAX_CELLS) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI):
        resolved_dir = data_dir or Path(os.environ.get("DATALENS_DATA_DIR") or DEFAULT_DATA_DIR)
        application.state.datasets = DatasetStore(resolved_dir, max_rows, max_cells)
        yield

    application = FastAPI(title="DataLens", version=__version__, lifespan=lifespan)
    application.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "[::1]", "testserver"]
    )

    @application.exception_handler(DatasetError)
    async def dataset_error(_request: Request, error: DatasetError):
        return JSONResponse(status_code=error.status, content={"code": error.code, "message": str(error)})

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
    def config() -> dict[str, int]:
        return {"max_upload_bytes": max_upload_bytes}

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

        def file_too_large() -> DatasetError:
            limit_mib = max_upload_bytes / (1024 * 1024)
            return DatasetError("file_too_large", f"文件大小超过 {limit_mib:g} MiB 上限。", 413)

        length = request.headers.get("content-length", "")
        if length.isdecimal() and int(length) > max_upload_bytes:
            raise file_too_large()
        chunks = bytearray()
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > max_upload_bytes:
                raise file_too_large()
            chunks.extend(chunk)

        store: DatasetStore = request.app.state.datasets
        return await run_in_threadpool(store.add, name, bytes(chunks))

    @application.get("/api/datasets/{dataset_id}")
    def summary(request: Request, dataset_id: str) -> DatasetSummary:
        return request.app.state.datasets.get(dataset_id)

    @application.get("/api/datasets/{dataset_id}/rows")
    def preview(
        request: Request,
        dataset_id: str,
        page: Annotated[int, Query(ge=1)] = 1,
        page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    ) -> DatasetPage:
        if page > max_rows:
            raise DatasetError("invalid_page", "页码超出上限。", 422)
        return request.app.state.datasets.page(dataset_id, page, page_size)

    @application.post("/api/datasets/{dataset_id}/preview")
    def process_preview(request: Request, dataset_id: str, plan: Plan) -> dict:
        return process(request.app.state.datasets, dataset_id, plan, max_upload_bytes)

    @application.post("/api/datasets/{dataset_id}/versions", status_code=201)
    def save_version(request: Request, dataset_id: str, plan: Save) -> DatasetSummary:
        return process(request.app.state.datasets, dataset_id, plan, max_upload_bytes)

    @application.get("/api/datasets/{dataset_id}/versions")
    def history(request: Request, dataset_id: str) -> list[dict]:
        return request.app.state.datasets.history(dataset_id)

    @application.get("/api/datasets/{dataset_id}/csv")
    def export_csv(request: Request, dataset_id: str) -> Response:
        store = request.app.state.datasets
        summary = store.get(dataset_id)
        return Response(store.read_bytes(summary), media_type="text/csv", headers={
            "Content-Disposition": f"attachment; filename=\"{summary.id}.csv\"; filename*=UTF-8''{quote(summary.filename, safe='')}",
            "X-Content-Type-Options": "nosniff",
        })

    @application.get("/api/datasets/{dataset_id}/quality")
    def quality(request: Request, dataset_id: str) -> QualityReport:
        return quality_report(request.app.state.datasets.read_data(dataset_id))

    @application.post("/api/datasets/{dataset_id}/quality/duplicates")
    def duplicates(request: Request, dataset_id: str, options: DuplicateRequest) -> DuplicateReport:
        return analyze_duplicates(request.app.state.datasets.read_data(dataset_id), options)

    @application.post("/api/datasets/{dataset_id}/quality/outliers")
    def outliers(request: Request, dataset_id: str, options: OutlierRequest) -> OutlierReport:
        return analyze_outliers(request.app.state.datasets.read_data(dataset_id), options)

    @application.post("/api/datasets/{dataset_id}/quality/time")
    def time_quality(request: Request, dataset_id: str, options: TimeRequest) -> TimeReport:
        return analyze_time(request.app.state.datasets.read_data(dataset_id), options)

    return application


app = create_app()
