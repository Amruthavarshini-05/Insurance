# Build from the repository root:  docker build -f services/policy-service/Dockerfile -t insurance/policy-service .
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /srv
COPY libs/py-common /opt/py-common
COPY services/policy-service/requirements.txt .
RUN pip install /opt/py-common -r requirements.txt && useradd --system --uid 10001 app
COPY services/policy-service/app ./app
USER 10001
EXPOSE 8003
HEALTHCHECK --interval=15s --timeout=3s --retries=5 CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8003/health')"
CMD ["uvicorn", "--factory", "app.main:create_app", "--host", "0.0.0.0", "--port", "8003"]
