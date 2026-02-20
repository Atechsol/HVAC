FROM python:3.12-slim

# Install uv (official method)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

# Copy project
COPY . .

# Install OS build dependencies, run dependency installation, then purge
# build tools in the same layer so they don't persist in the final image.
RUN apt-get update \
 && (apt-get install -y --no-install-recommends \
		build-essential \
		python3-dev \
		libffi-dev \
		libevdev-dev \
		linux-headers-amd64 \
	 || apt-get install -y --no-install-recommends \
		build-essential \
		python3-dev \
		libffi-dev \
		libevdev-dev) \
 && uv sync --frozen --no-cache --no-install-project \
 && apt-get remove --purge -y build-essential python3-dev libffi-dev libevdev-dev linux-headers-amd64 || true \
 && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/* /root/.cache

EXPOSE 8000

# Run FastAPI directly from venv
CMD ["/app/.venv/bin/fastapi", "run", "main.py", "--host", "0.0.0.0", "--port", "8000"]
