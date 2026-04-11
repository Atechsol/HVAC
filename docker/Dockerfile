FROM python:3.12-slim

# Install uv (official method)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

# Set workdir to /app and copy only Backend/ contents
WORKDIR /app
COPY ../.. /app

# Install generic Linux kernel headers for evdev build
RUN apt-get update && apt-get install -y linux-headers-amd64 build-essential && rm -rf /var/lib/apt/lists/*

# Set workdir to Backend for dependency install
WORKDIR /app/Backend
# Install dependencies (uses uv.lock for reproducible builds)
RUN uv sync --frozen --no-cache --no-install-project

EXPOSE 8000

# Run FastAPI directly from venv
CMD ["/app/Backend/.venv/bin/fastapi", "run", "main.py", "--host", "0.0.0.0", "--port", "8000"]
