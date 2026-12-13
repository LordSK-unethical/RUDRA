# ADR-0002: CPU-only PyTorch; initially lean-but-complete stack

- **Status:** accepted (foundation)
- **Context:** dev machine has AMD Radeon iGPU (no CUDA). Default Windows
  torch wheels bundle CUDA (multi-GB). Foundation needs torch importable,
  not performant.
- **Decision:** `[tool.uv.sources] torch` pinned to the PyTorch CPU index.
  Install the prescribed stack (numpy/scipy/polars/pandas/pyarrow/duckdb/
  gymnasium/deap/sqlalchemy/psycopg/alembic/fastapi/uvicorn/pydantic/
  prometheus-client/mlflow) + dev tools (pytest/hypothesis/httpx/ruff/mypy/
  pre-commit). Redis stays compose-profile-only (nothing needs it).
- **Consequences:** smaller/faster installs on this host; revisit via ADR
  when CUDA hardware exists. MLflow is lazy-imported and disabled by default.
