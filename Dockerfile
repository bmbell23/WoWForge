FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TZ=America/Denver

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl tzdata \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY pyproject.toml version.txt ./
COPY src ./src
COPY alembic ./alembic
COPY alembic.ini ./
COPY scripts ./scripts
COPY addons ./addons

RUN pip install --no-cache-dir -e .

RUN mkdir -p /app/data /app/logs \
    && useradd -u 1000 -m wowforge \
    && chown -R wowforge:wowforge /app
USER wowforge

EXPOSE 8019

HEALTHCHECK --interval=30s --timeout=10s --retries=3 --start-period=40s \
    CMD curl -f http://localhost:8019/health || exit 1

CMD ["python", "scripts/container_startup.py"]
