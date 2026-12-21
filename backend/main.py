"""FastAPI application entry point for ROOTCAUSE AI."""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import router
from backend.config import settings_manager
from backend.database.models import init_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = settings_manager.get()
    init_database(cfg.database_path)
    yield


def create_app() -> FastAPI:
    cfg = settings_manager.get()
    app = FastAPI(
        title="ROOTCAUSE AI",
        description="Autonomous Multi-Agent Incident Detection and Root Cause Diagnosis System (READ-ONLY)",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "OPTIONS"],
        allow_headers=["*"],
    )
    app.include_router(router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = settings_manager.get()
    uvicorn.run("backend.main:app", host=cfg.api_host, port=cfg.api_port, reload=False)
