FROM python:3.11.18-slim-bookworm AS base

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

FROM base AS build
WORKDIR /build
COPY requirements.txt .
RUN python -m venv --without-pip /opt/venv
RUN --mount=type=secret,id=pip_ca,target=/run/secrets/pip-ca.pem \
    if [ -f /run/secrets/pip-ca.pem ]; then export PIP_CERT=/run/secrets/pip-ca.pem; fi; \
    pip --python /opt/venv install --no-cache-dir --require-hashes -r requirements.txt

FROM base AS runtime
LABEL org.opencontainers.image.source="https://github.com/fouratjebali/CI-CD-SecureShip"
RUN python -m pip uninstall -y pip setuptools wheel \
    && rm -rf /usr/local/lib/python3.11/ensurepip \
    && useradd -m -u 10001 appuser \
    && mkdir -p /data && chown appuser:appuser /data
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY app/ ./app/
USER appuser
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health/ready', timeout=3)" || exit 1
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
