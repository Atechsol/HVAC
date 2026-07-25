FROM python:3.12-slim


# Install uv (official method)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy project
COPY . .

# Install generic Linux kernel headers for evdev build
RUN apt-get update && apt-get install -y linux-headers-amd64 build-essential && rm -rf /var/lib/apt/lists/*

# Install dependencies (uses uv.lock for reproducible builds)
RUN uv sync --frozen --no-cache --no-install-project

EXPOSE 8000

# Run FastAPI directly from venv (PORT env var, e.g. set by Render, overrides default 8000)
CMD ["sh", "-c", "/app/.venv/bin/fastapi run main.py --host 0.0.0.0 --port ${PORT:-8000}"]