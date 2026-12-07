# Build from the repository root:  docker build -f services/claims-service/Dockerfile -t insurance/claims-service .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY libs/py-common /opt/py-common
COPY services/claims-service/requirements.txt .
# OCR for photos and scanned PDFs (gpt-oss-20b only reads text)
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng poppler-utils \
    && rm -rf /var/lib/apt/lists/*
RUN pip install /opt/py-common -r requirements.txt && useradd --system --uid 10001 app
COPY services/claims-service/app ./app
USER 10001
EXPOSE 8010
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8010/health')"
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8010"]
