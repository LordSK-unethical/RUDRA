from __future__ import annotations

import platform

from fastapi import APIRouter

from rudra import __version__
from rudra.api.schemas.system import SystemInfo
from rudra.core.config import get_settings

router = APIRouter(prefix="/api/v1/system", tags=["system"])


@router.get("/info", response_model=SystemInfo)
def system_info() -> SystemInfo:
    s = get_settings()
    return SystemInfo(
        app="rudra",
        version=__version__,
        mode=s.mode.value,
        environment=s.environment,
        python_version=platform.python_version(),
        simulation_only=True,
    )
