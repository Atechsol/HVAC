FROM python:3.12-slim

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_CACHE_DIR=/tmp/uv-cache \
    UV_NO_CACHE=1

# Create app user
RUN groupadd -r appuser && useradd -r -g appuser appuser

# Install system dependencies
RUN apt-get update && apt-get install -y curl \
    && rm -rf /var/lib/apt/lists/*

# Ensure /home/appuser/.cache/uv exists and is writable
RUN mkdir -p /home/appuser/.cache/uv && chown -R appuser:appuser /home/appuser/.cache/uv && chmod -R 777 /home/appuser/.cache/uv

# Create uv cache directory (IMPORTANT: before uv runs)
RUN mkdir -p /tmp/uv-cache && chmod -R 777 /tmp/uv-cache

# Set work directory
WORKDIR /app

# Copy dependency files first
COPY ../pyproject.toml ../uv.lock ./

# Install uv and dependencies
RUN pip install --no-cache-dir uv \
    && uv sync --frozen --no-install-project --no-dev

# Copy application code
COPY .. .

# Fix ownership ONCE
RUN chown -R appuser:appuser /app

# Switch to appuser
USER appuser

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/ || exit 1

# Run app
CMD ["/app/.venv/bin/uv", "run", "--frozen", "fastapi", "run", "main.py", "--host", "0.0.0.0", "--port", "8000", "--cache-dir", "/tmp/uv-cache"]
