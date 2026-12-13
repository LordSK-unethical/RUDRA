"""Print machine/toolchain facts (no assumptions). Exit 1 if Python < 3.12
or >= 3.13 (project target), else 0. Docker/uv absence is reported, not fatal
here (setup scripts handle installation)."""

from __future__ import annotations

import platform
import shutil
import sys


def main() -> int:
    print(f"OS: {platform.platform()}")
    print(f"Machine: {platform.machine()} | Processor: {platform.processor() or 'unknown'}")
    print(f"Python: {sys.version.split()[0]} ({sys.executable})")
    ok = (3, 12) <= sys.version_info[:2] < (3, 13)
    print(
        f"Python 3.12 target: {'OK' if ok else 'MISMATCH — run via uv, which provisions 3.12 from .python-version'}"
    )
    for tool in ("uv", "git", "docker"):
        found = shutil.which(tool)
        print(f"{tool}: {found or 'NOT FOUND (see docs/DEVELOPMENT_SETUP.md)'}")
    print("GPU/CUDA: project foundation is CPU-only; no CUDA assumed.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
