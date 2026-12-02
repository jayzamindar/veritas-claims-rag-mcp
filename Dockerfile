# syntax=docker/dockerfile:1

FROM python:3.13-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /build

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY pyproject.toml README.md ./
COPY src ./src

RUN pip install --no-cache-dir . \
    && find /opt/venv -type d -name "__pycache__" -exec rm -rf {} + \
    && find /opt/venv -type f -name "*.pyc" -delete


FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    PATH="/opt/venv/bin:$PATH" \
    DB_PATH="/app/data/veritas_ledger.db" \
    AUDIT_LOG_DIR="/app/audit_logs" \
    PORT="8080"

RUN groupadd --gid 10001 sentinel \
    && useradd --uid 10001 --gid 10001 --shell /usr/sbin/nologin --create-home sentinel \
    && mkdir -p /app/data /app/audit_logs /app/config /app/prompts \
    && chown -R sentinel:sentinel /app

WORKDIR /app

COPY --from=builder --chown=sentinel:sentinel /opt/venv /opt/venv
COPY --chown=sentinel:sentinel config ./config
COPY --chown=sentinel:sentinel prompts ./prompts

USER 10001:10001

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/health', timeout=3)"]

CMD ["uvicorn", "veritas_claims_rag_mcp.mcp.server_sse:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080"]
