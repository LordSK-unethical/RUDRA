"""FastAPI application factory. No broker/execution endpoints exist."""

from __future__ import annotations

from fastapi import FastAPI

from rudra import __version__
from rudra.api.routes.health import router as health_router
from rudra.api.routes.system import router as system_router
from rudra.core.config import Settings, get_settings
from rudra.core.logging import configure_logging, get_logger


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_file)
    log = get_logger("api")
    app = FastAPI(
        title="RUDRA — Autonomous Trading Intelligence",
        version=__version__,
        description="Simulation-only research foundation. No live execution.",
    )
    # readiness probe uses a lazily-checked engine handle
    try:
        from rudra.database.connection import make_engine

        engine = make_engine(settings.database_url)
    except Exception as exc:  # readiness must report, not crash startup
        log.warning("database engine unavailable at startup: %s", exc)
        engine = None
    app.state.engine = engine
    app.state.settings = settings
    app.include_router(health_router)
    app.include_router(system_router)
    log.info("RUDRA API initialised (mode=%s)", settings.mode.value)
    return app


__all__ = ["create_app"]
