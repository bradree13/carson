from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from carson import __version__
from carson.config import FRONTEND_DIST_DIR
from carson.db import init_db
from carson.routers import batches, chat, dashboard, equipment, inventory, library, orders, recipes, schedule, settings


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    init_db()
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Carson — Big Trees Brewing",
        version=__version__,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    app.include_router(dashboard.router)
    app.include_router(equipment.router)
    app.include_router(inventory.router)
    app.include_router(library.router)
    app.include_router(recipes.router)
    app.include_router(schedule.router)
    app.include_router(orders.router)
    app.include_router(batches.router)
    app.include_router(settings.router)
    app.include_router(chat.router)

    # Serve compiled React PWA when frontend/dist exists
    if FRONTEND_DIST_DIR.is_dir():
        assets_dir = FRONTEND_DIST_DIR / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}")
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API route not found")
            candidate = FRONTEND_DIST_DIR / full_path
            if full_path and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(str(FRONTEND_DIST_DIR / "index.html"))

    return app


app = create_app()
