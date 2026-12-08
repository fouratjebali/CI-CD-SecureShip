FROM python:3.11.18-slim-bookworm

RUN useradd -m -u 10001 appuser
WORKDIR /app

COPY requirements.txt .
RUN --mount=type=secret,id=pip_ca,target=/run/secrets/pip-ca.pem \
    if [ -f /run/secrets/pip-ca.pem ]; then export PIP_CERT=/run/secrets/pip-ca.pem; fi; \
    pip install --no-cache-dir --require-hashes -r requirements.txt

COPY app/ ./app/
RUN mkdir -p /data && chown appuser:appuser /data

USER appuser
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3)" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
