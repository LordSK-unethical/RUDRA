#!/usr/bin/env bash
# RUDRA Unix/macOS/WSL setup.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! command -v uv >/dev/null 2>&1; then
  echo "uv not found — installing..."
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv --version
uv sync --all-extras --group dev
uv run python scripts/verify_environment.py
echo "Setup complete. Run: make test   (or: uv run pytest)"
