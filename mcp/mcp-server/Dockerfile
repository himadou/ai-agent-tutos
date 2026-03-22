# ---- Base image ----
FROM python:3.12-slim AS base

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app

# Copy dependency files first (better layer caching)
COPY pyproject.toml uv.lock ./

# Sync dependencies into a fixed location, no .venv needed
RUN uv sync --frozen --no-dev

# Copy application code
COPY main.py .

# ---- Runtime ----
FROM python:3.12-slim AS runtime

WORKDIR /app

# Copy uv binary and installed packages from base
COPY --from=base /usr/local/bin/uv /usr/local/bin/uv
COPY --from=base /app /app

EXPOSE 8080

CMD ["uv", "run", "uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8080"]
