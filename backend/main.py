"""FastAPI application entry point for ROOTCAUSE AI."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.api.routes import router
from backend.config import settings_manager
from backend.database.models import init_database
from backend.security.auth import UserRole, auth_service
from backend.security.middleware import (
    CSRFMiddleware,
    PerformanceTelemetryMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)


logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    cfg = settings_manager.get()
    init_database(cfg.database_path)
    # Optional environment-driven initial admin bootstrap (never hardcoded!)
    if (
        cfg.bootstrap_admin_email
        and cfg.bootstrap_admin_password
        and auth_service.count_users(cfg.database_path) == 0
    ):
        try:
            auth_service.register_user(
                email=cfg.bootstrap_admin_email,
                password=cfg.bootstrap_admin_password,
                full_name=cfg.bootstrap_admin_name,
                role=UserRole.ADMIN,
                allow_admin_role=True,
                db_path=cfg.database_path,
            )
            logger.info("Bootstrapped initial administrator account from environment variables.")
        except Exception as exc:
            logger.warning("Admin bootstrap skipped: %s", exc)
    yield


def create_app() -> FastAPI:
    cfg = settings_manager.get()
    is_prod = cfg.environment.lower() == "production"
    app = FastAPI(
        title="ROOTCAUSE AI",
        description="Autonomous Multi-Agent Incident Detection and Root Cause Diagnosis System (READ-ONLY)",
        version="2.0.0",
        lifespan=lifespan,
        docs_url=None if is_prod else "/docs",
        redoc_url=None if is_prod else "/redoc",
    )

    @app.exception_handler(Exception)
    async def safe_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled server error on %s", request.url.path)
        return JSONResponse(
            status_code=500,
            content={"detail": "An internal server error occurred. Reference server logs for details."},
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )
    app.add_middleware(SecurityHeadersMiddleware, is_production=is_prod)
    app.add_middleware(CSRFMiddleware)
    app.add_middleware(
        RateLimitMiddleware,
        requests_per_minute=cfg.rate_limit_per_minute,
        auth_requests_per_minute=cfg.auth_rate_limit_per_minute,
        workflow_requests_per_minute=cfg.workflow_rate_limit_per_minute,
    )
    app.add_middleware(PerformanceTelemetryMiddleware)
    app.include_router(router)
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    cfg = settings_manager.get()
    uvicorn.run("backend.main:app", host=cfg.api_host, port=cfg.api_port, reload=False)
