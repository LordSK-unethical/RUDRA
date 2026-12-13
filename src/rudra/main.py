"""CLI entry point (`rudra`). Foundation only: prints system info."""

from __future__ import annotations

import platform
import sys

from rudra import __version__
from rudra.core.config import get_settings


def main() -> int:
    """Print minimal, non-sensitive system information."""
    settings = get_settings()
    print(f"RUDRA {__version__} | mode={settings.mode.value} | env={settings.environment}")
    print(f"python={sys.version.split()[0]} platform={platform.platform()}")
    print("simulation-only foundation: no broker connection, no live execution")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
