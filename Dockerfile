# syntax=docker/dockerfile:1

# Stage 1: build the web app (React + TypeScript). Only the static files are kept.
FROM node:22-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build -- --outDir /web/dist

# Stage 2: the Python app.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Tesseract for OCR of scans and photos (orientation data included)
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng tesseract-ocr-osd \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE alembic.ini ./
COPY src ./src
COPY --from=web /web/dist ./src/docuflow/web/static/app
RUN pip install ".[claude]"

# Run as an unprivileged user
RUN useradd --create-home --uid 10001 app && mkdir -p /data && chown app:app /data
USER app

ENV DOCUFLOW_DATA_DIR=/data \
    DOCUFLOW_HOST=0.0.0.0 \
    DOCUFLOW_ALLOWED_HOSTS=localhost,127.0.0.1

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s CMD ["docuflow", "health"]
CMD ["docuflow", "serve"]
