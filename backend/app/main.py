from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.app.config import DEMO_NOTICE, FRONTEND_DIST
from backend.app.core import risk, seed
from backend.app.database import init_db
from backend.app.routers.api import router as api_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    init_db()
    seed.ensure_seed()
    try:
        risk.load_model()
    except Exception:
        logger.exception("Failed to load or train risk model during startup; continuing.")
    yield


app = FastAPI(
    title="TraceGuard API",
    version="1.0.0",
    description="Trace a reported scam payment, score every account on the trail, and act in proportion.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)

_landing_dir = Path(FRONTEND_DIST).parent / "landing"
_landing_html = _landing_dir / "index.html"

if _landing_dir.is_dir() and _landing_html.is_file():
    app.mount("/landing", StaticFiles(directory=str(_landing_dir)), name="landing")

    @app.get("/", include_in_schema=False)
    def landing_page() -> FileResponse:
        return FileResponse(_landing_html)

_dist_path = Path(FRONTEND_DIST)
_index_html = _dist_path / "index.html"

if _dist_path.is_dir() and _index_html.is_file():
    _assets_dir = _dist_path / "assets"
    if _assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)), name="assets")

    @app.get("/app", include_in_schema=False)
    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_catch_all(full_path: str = "") -> FileResponse:
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        if full_path:
            candidate = _dist_path / full_path
            if candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(_index_html)
else:

    @app.get("/")
    def root_info() -> dict[str, str]:
        return {
            "name": "TraceGuard API",
            "version": "1.0.0",
            "description": "Trace a reported scam payment, score every account on the trail, and act in proportion.",
            "notice": DEMO_NOTICE,
            "docs": "/docs",
            "health": "/api/health",
        }
