FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Worker needs Docker CLI to manage sandbox containers
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        curl && \
    curl -fsSL https://get.docker.com | sh && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/*

RUN groupadd --gid 1001 rre && \
    useradd --uid 1001 --gid rre --groups docker --shell /bin/bash --create-home rre

WORKDIR /opt/rre

# Install uv for fast dependency resolution
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-editable

COPY app/ app/
COPY migrations/ migrations/
COPY alembic.ini .

RUN chown -R rre:rre /opt/rre

USER rre

CMD ["uv", "run", "python", "-m", "app.workers.runner"]
