# syntax=docker/dockerfile:1

# --- Web UI (Vite → source/apiripple/web/static) ---
FROM node:22-bookworm-slim AS web-build
WORKDIR /web
COPY web/package.json web/package-lock.json /web/
COPY web/vendor /web/vendor
RUN npm ci
COPY web /web
RUN npm run build

# --- Python app ---
FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates openssl \
    && rm -rf /var/lib/apt/lists/*

COPY docker/install-ca-certs.sh /tmp/install-ca-certs.sh
COPY docker/certs/ /tmp/custom-ca/
RUN sed -i 's/\r$//' /tmp/install-ca-certs.sh \
    && chmod +x /tmp/install-ca-certs.sh \
    && /tmp/install-ca-certs.sh /tmp/custom-ca \
    && rm -rf /tmp/custom-ca /tmp/install-ca-certs.sh

ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt

COPY pyproject.toml README.md /app/
COPY source /app/source
COPY --from=web-build /source/apiripple/web/static /app/source/apiripple/web/static

COPY docker/wheelhouse/ /wheelhouse/
RUN if [ -f /wheelhouse/.offline-ready ]; then \
      pip install --no-index --find-links=/wheelhouse --no-cache-dir "setuptools>=68" \
      && pip install --no-index --find-links=/wheelhouse --no-build-isolation --no-cache-dir .; \
    else \
      pip install \
        --trusted-host pypi.org \
        --trusted-host pypi.python.org \
        --trusted-host files.pythonhosted.org \
        --no-cache-dir "setuptools>=68" \
      && pip install \
        --trusted-host pypi.org \
        --trusted-host pypi.python.org \
        --trusted-host files.pythonhosted.org \
        --no-build-isolation \
        --no-cache-dir .; \
    fi

# Must be set before seeding config (avoids workspace ↔ config import cycle in site-packages).
ENV APIRIPPLE_CONFIG_DIR=/app/config \
    APIRIPPLE_DATA_DIR=/data \
    APIRIPPLE_VAULT_DIR=/vault \
    APIRIPPLE_UI_BIND_HOST=0.0.0.0

RUN mkdir -p /app/config \
    && python -c "from pathlib import Path; from apiripple.workspace import seed_config_templates; seed_config_templates(Path('/app/config'))"

RUN useradd --create-home --uid 10001 apiripple \
    && mkdir -p /data /vault \
    && chown -R apiripple:apiripple /app /data /vault

USER apiripple

HEALTHCHECK --interval=60s --timeout=10s --start-period=30s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8765/healthz || exit 1

# One process: the API, the UI and the only scheduler.
CMD ["apiripple", "serve", "--host", "0.0.0.0", "--port", "8765", "--headless"]
