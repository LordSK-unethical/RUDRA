FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# uv for reproducible installs (pinned by copying from the official image)
COPY --from=ghcr.io/astral-sh/uv:0.13 /uv /uvx /usr/local/bin/

COPY pyproject.toml uv.lock .python-version README.md ./
COPY src ./src

RUN uv sync --frozen --no-dev --no-editable \
    && uv pip install --python /app/.venv/bin/python pip 2>/dev/null || true

# Dedicated non-root user; no credentials baked into the image.
RUN useradd --create-home --uid 10001 rudra \
    && chown -R rudra:rudra /app
USER rudra

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/health', timeout=3)"

CMD ["/app/.venv/bin/uvicorn", "rudra.api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
