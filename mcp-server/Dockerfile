FROM python:3.13-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

COPY requirements.txt ./
RUN pip install --upgrade pip && pip install --no-cache-dir -r requirements.txt

FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app
RUN groupadd --system mcp && useradd --system --gid mcp mcpuser

COPY --from=builder /opt/venv /opt/venv
COPY app ./app

RUN chown -R mcpuser:mcp /app
USER mcpuser
STOPSIGNAL SIGTERM

# Runs standalone stdio transport for MCP clients (not exposed in Docker Compose by default)
CMD ["python", "-m", "app.server"]
