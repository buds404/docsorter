FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# Tesseract for OCR of scans and photos
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install ".[claude]"

# Run as an unprivileged user
RUN useradd --create-home --uid 10001 app && mkdir -p /data && chown app:app /data
USER app

ENV DOCSORTER_DATA_DIR=/data \
    DOCSORTER_HOST=0.0.0.0 \
    DOCSORTER_ALLOWED_HOSTS=localhost,127.0.0.1

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
CMD ["docsorter", "serve"]
