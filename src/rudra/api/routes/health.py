"""Liveness vs readiness: /health never depends on the DB;
/health/ready pings it and returns 503 when unavailable."""

from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "rudra"}


@router.get("/health/ready")
def ready(request: Request) -> JSONResponse:
    engine = getattr(request.app.state, "engine", None)
    if engine is None:
        return JSONResponse(
            status_code=200, content={"status": "ready", "database": "not-configured"}
        )
    from rudra.database.connection import ping

    ok = ping(engine)
    if ok:
        return JSONResponse(status_code=200, content={"status": "ready", "database": "ok"})
    return JSONResponse(status_code=503, content={"status": "not_ready", "database": "unavailable"})
