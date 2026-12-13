# ADR-0001: Python 3.12, uv, src layout

- **Status:** accepted (foundation)
- **Context:** dev machine ships Python 3.13/3.15; project target is 3.12
  for dependency maturity (torch/mlflow ecosystem). Reproducibility needed.
- **Decision:** `uv` + `pyproject.toml` + `uv.lock` + `.python-version`
  (3.12) + `.venv`; src layout (`src/rudra`); hatchling build.
- **Consequences:** `uv` provisions 3.12 on any host; `uv sync --frozen`
  reproduces the environment. CPU-only torch index (ADR-0002).
