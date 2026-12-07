# Build from the repository root:  docker build -f services/premium-service/Dockerfile -t insurance/premium-service .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY libs/py-common /opt/py-common
COPY services/premium-service/requirements.txt .
RUN pip install /opt/py-common -r requirements.txt && useradd --system --uid 10001 app
COPY services/premium-service/app ./app
USER 10001
EXPOSE 8004
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8004/health')"
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8004"]
