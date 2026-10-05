FROM python:3.13-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/*

ARG SUPERCRONIC_VERSION=v0.2.33
RUN curl -fsSL -o /usr/local/bin/supercronic \
    "https://github.com/aptible/supercronic/releases/download/${SUPERCRONIC_VERSION}/supercronic-linux-amd64" \
    && chmod +x /usr/local/bin/supercronic

COPY pyproject.toml README.md /app/
COPY config /app/config
COPY source /app/source
COPY vault-templates /app/vault-templates

RUN pip install --no-cache-dir .

ENV TAS_DATA_DIR=/data \
    TAS_VAULT_DIR=/vault \
    TAS_STAGING_DIR=/staging

COPY docker/crontab /etc/crontab

CMD ["supercronic", "/etc/crontab"]
