# syntax=docker/dockerfile:1
FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates openssl \
    && rm -rf /var/lib/apt/lists/*

# Optional roots in docker/certs/ (corp SSL inspection). See docker/certs/README.md
COPY docker/install-ca-certs.sh /tmp/install-ca-certs.sh
COPY docker/certs/ /tmp/custom-ca/
RUN sed -i 's/\r$//' /tmp/install-ca-certs.sh \
    && chmod +x /tmp/install-ca-certs.sh \
    && /tmp/install-ca-certs.sh /tmp/custom-ca \
    && rm -rf /tmp/custom-ca /tmp/install-ca-certs.sh

ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt \
    REQUESTS_CA_BUNDLE=/etc/ssl/certs/ca-certificates.crt \
    PIP_CERT=/etc/ssl/certs/ca-certificates.crt

ARG SUPERCRONIC_VERSION=v0.2.33
RUN curl -fsSL -o /usr/local/bin/supercronic \
    "https://github.com/aptible/supercronic/releases/download/${SUPERCRONIC_VERSION}/supercronic-linux-amd64" \
    && chmod +x /usr/local/bin/supercronic

COPY pyproject.toml README.md /app/
COPY config /app/config
COPY source /app/source
COPY vault-templates /app/vault-templates

# Offline install when docker/wheelhouse/*.whl exists (corp PyPI); else online pip with trusted-host.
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

ENV TAS_CONFIG_DIR=/app/config \
    TAS_DATA_DIR=/data \
    TAS_VAULT_DIR=/vault \
    TAS_STAGING_DIR=/vault/.tas-sync-staging

RUN useradd --create-home --uid 10001 tassync \
    && mkdir -p /data /vault \
    && chown -R tassync:tassync /app /data /vault

COPY docker/crontab /etc/crontab
RUN chown tassync:tassync /etc/crontab

USER tassync

HEALTHCHECK --interval=60s --timeout=30s --start-period=30s --retries=3 \
    CMD tas-sync doctor || exit 1

CMD ["supercronic", "/etc/crontab"]
