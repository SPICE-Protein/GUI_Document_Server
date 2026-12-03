"""Application factory and SPA hosting."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from . import __version__
from .api import (
    admin,
    auth,
    boards,
    content,
    documents,
    events,
    folders,
    inventory,
    libraries,
    locks,
    server,
    threads,
    tokens,
    users,
    versions,
)
from .config import Settings, get_settings
from .database import create_engine, create_schema, create_session_factory
from .services.storage import BlobStore

ROUTERS = [
    server.router,
    auth.router,
    tokens.router,
    users.router,
    libraries.router,
    folders.router,
    documents.router,
    versions.router,
    content.router,
    locks.router,
    threads.router,
    boards.router,
    inventory.router,
    events.router,
    admin.router,
]


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = create_engine(settings.database_url)
    session_factory = create_session_factory(engine)
    store = BlobStore(settings.storage_dir)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        await create_schema(engine)
        yield
        await engine.dispose()

    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.store = store

    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["ETag", "Content-Disposition"],
        )

    for router in ROUTERS:
        app.include_router(router)

    @app.get("/api/health")
    async def health() -> dict:
        return {"ok": True, "app": settings.app_name, "version": __version__}

    frontend: Path = settings.frontend_dir

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa(full_path: str):
        if full_path.startswith("api/") or full_path == "api":
            raise HTTPException(status_code=404, detail="not found")
        root = frontend.resolve()
        candidate = (root / full_path).resolve()
        if (candidate == root or root in candidate.parents) and candidate.is_file():
            return FileResponse(candidate)
        index = root / "index.html"
        if index.is_file():
            return FileResponse(index)
        return JSONResponse(
            status_code=404,
            content={"detail": "frontend is not built", "frontend_dir": str(frontend)},
        )

    return app


app = create_app()
