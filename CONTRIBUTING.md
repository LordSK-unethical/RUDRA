# Contributing

1. Branch from `main`; keep changes small and verifiable.
2. Match existing style: type annotations, docstrings on public interfaces,
   no monoliths, no strategy rules in framework code.
3. Run the full gate before opening a PR:
   `uv run ruff check src tests scripts && uv run ruff format --check src tests scripts && uv run mypy src && uv run pytest`
4. New subsystem boundaries → update `docs/ARCHITECTURE.md` and add an ADR
   under `docs/ARCHITECTURAL_DECISIONS/` for significant decisions.
5. Never commit secrets, `.env`, data files, or generated artifacts.
6. Never describe planned features as implemented; tests must prove claims.
