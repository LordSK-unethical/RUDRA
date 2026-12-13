from __future__ import annotations

from pydantic import BaseModel


class SystemInfo(BaseModel):
    app: str
    version: str
    mode: str
    environment: str
    python_version: str
    simulation_only: bool = True
