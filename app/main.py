import logging
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from app.api import agent, documents, extract, query, search
from app.api.deps import require_api_key
from app.config import Settings, get_settings
from app.errors import AppError
from app.logging_config import configure_logging, request_id_var
from app.schemas.api import ErrorResponse
from app.services import Services, build_services

logger = logging.getLogger(__name__)


def _error(status: int, error: str, detail: str | None) -> JSONResponse:
    body = ErrorResponse(error=error, detail=detail, request_id=request_id_var.get())
    return JSONResponse(status_code=status, content=body.model_dump())


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or (services.settings if services else get_settings())
    configure_logging(settings.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if services is None:
            settings.validate_keys()
            app.state.services = build_services(settings)
        else:
            app.state.services = services
        reranker = app.state.services.retriever.reranker
        if reranker is not None and hasattr(reranker, "warm_up"):
            try:
                reranker.warm_up()
            except Exception as e:
                logger.warning("Reranker warm-up failed (%s); search will fall back to fused ranking", e)
        logger.info(
            "Started: llm=%s embeddings=%s vector_store=%s data_dir=%s",
            settings.model_label,
            settings.embedding_provider,
            settings.vector_store,
            settings.data_dir,
        )
        yield

    app = FastAPI(
        title="RAG Document Processing PoC",
        version="0.1.0",
        description="Upload documents, search them semantically, ask grounded questions, "
        "extract structured JSON and run a tool-calling agent.",
        lifespan=lifespan,
    )

    @app.middleware("http")
    async def request_id_middleware(request: Request, call_next):
        token = request_id_var.set(request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12])
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id_var.get()
            return response
        finally:
            request_id_var.reset(token)

    @app.exception_handler(AppError)
    async def app_error_handler(_: Request, exc: AppError) -> JSONResponse:
        if exc.status_code >= 500:
            logger.warning("%s: %s", exc.error, exc.detail)
        return _error(exc.status_code, exc.error, exc.detail)

    @app.exception_handler(Exception)
    async def unhandled_error_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled error")
        return _error(500, "internal_error", type(exc).__name__)

    @app.get("/health", tags=["health"])
    def health(request: Request) -> dict:
        return {
            "data_id": request.app.state.services.data_id,
            "status": "ok",
            "llm_provider": settings.llm_provider,
            "llm_model": settings.chat_model_name,
            "embedding_provider": settings.embedding_provider,
            "vector_store": settings.vector_store,
            "retrieval_mode": settings.retrieval_mode,
            "reranker": settings.reranker,
        }

    for router in (documents.router, search.router, query.router, extract.router, agent.router):
        app.include_router(router, dependencies=[Depends(require_api_key)])
    mount_ui(app, settings.ui_dist_dir)
    return app


def mount_ui(app: FastAPI, dist: Path) -> None:
    """Serve the built single-page app under /ui (client-side routes fall back to index.html)."""
    dist = dist.resolve()
    index = dist / "index.html"
    if not index.exists():
        logger.info("UI build not found at %s; serving API only", dist)

        @app.get("/", include_in_schema=False)
        def root_api_only() -> RedirectResponse:
            return RedirectResponse("/docs")

        return

    if (dist / "assets").is_dir():
        app.mount("/ui/assets", StaticFiles(directory=dist / "assets"), name="ui-assets")

    @app.get("/", include_in_schema=False)
    def root() -> RedirectResponse:
        return RedirectResponse("/ui/")

    @app.get("/ui", include_in_schema=False)
    @app.get("/ui/{path:path}", include_in_schema=False)
    def ui(path: str = "") -> FileResponse:
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist):
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


app = create_app()
