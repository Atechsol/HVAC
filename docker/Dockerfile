FROM python:3.12-slim

# Environment variables
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_CACHE_DIR=/tmp/uv-cache \
    UV_NO_CACHE=1

# Create deploy user with a home directory
RUN groupadd -r deploy \
 && useradd -m -d /home/deploy -s /bin/bash -g deploy deploy

# Install system dependencies
RUN apt-get update && apt-get install -y curl \
 && rm -rf /var/lib/apt/lists/*

# Prepare cache directories
RUN mkdir -p /home/deploy/.cache/uv /tmp/uv-cache \
 && chown -R deploy:deploy /home/deploy /tmp/uv-cache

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
RUN chown -R deploy:deploy /app

# Switch to deploy user
USER deploy

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=30s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/ || exit 1

# Run app
CMD ["/app/.venv/bin/uv", "run", "--frozen", "fastapi", "run", "main.py", "--host", "0.0.0.0", "--port", "8000"]
