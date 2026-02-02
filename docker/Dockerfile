FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    UV_CACHE_DIR=/home/appuser/.cache/uv

RUN groupadd -r appuser \
 && useradd -m -d /home/appuser -s /bin/bash -g appuser appuser

RUN apt-get update && apt-get install -y curl \
 && rm -rf /var/lib/apt/lists/*

RUN mkdir -p /home/appuser/.cache/uv \
 && chown -R appuser:appuser /home/appuser

WORKDIR /app

COPY pyproject.toml uv.lock ./

RUN pip install --no-cache-dir uv \
 && uv sync --frozen --no-install-project --no-dev

COPY . .

RUN chown -R appuser:appuser /app

USER appuser
ENV HOME=/home/appuser

EXPOSE 8000

CMD ["/app/.venv/bin/uv", "run", "--frozen", "fastapi", "run", "main.py", "--host", "0.0.0.0", "--port", "8000"]
