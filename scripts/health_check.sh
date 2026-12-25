#!/usr/bin/env bash
set -euo pipefail

# Verify Gitlee API, Celery worker, Nginx status, loopback health endpoints, and host memory.
# Optional argument $1: public HTTPS health base URL (e.g. https://api.yourdomain.com)

API_HOST="${API_HOST:-127.0.0.1}"
API_PORT="${API_PORT:-8000}"
EXTERNAL_BASE="${1:-}"

if [ -f /etc/gitlee/.env.production ]; then
  # Read only non-secret API_HOST / API_PORT safely without executing arbitrary shell code
  PARSED_HOST="$(grep -E '^API_HOST=' /etc/gitlee/.env.production | head -n1 | cut -d'=' -f2- | tr -d '\"'\'' ' || true)"
  PARSED_PORT="$(grep -E '^API_PORT=' /etc/gitlee/.env.production | head -n1 | cut -d'=' -f2- | tr -d '\"'\'' ' || true)"
  [ -n "${PARSED_HOST}" ] && API_HOST="${PARSED_HOST}"
  [ -n "${PARSED_PORT}" ] && API_PORT="${PARSED_PORT}"
fi

BASE_URL="http://${API_HOST}:${API_PORT}"

echo "=== Service States ==="
for svc in gitlee-api gitlee-worker nginx; do
  STATE="$(systemctl is-active "${svc}" 2>/dev/null || echo 'inactive')"
  echo "${svc}: ${STATE}"
  if [ "${svc}" != "nginx" ] && [ "${STATE}" != "active" ]; then
    echo "ERROR: Required service ${svc} is not active." >&2
    exit 1
  fi
done

echo "=== Loopback Health Probes (${BASE_URL}) ==="
for path in /health /health/ready /api/v1/health; do
  STATUS="000"
  for attempt in 1 2 3 4 5; do
    STATUS="$(curl -sS -o /tmp/gitlee_health.json -w "%{http_code}" --max-time 5 "${BASE_URL}${path}" || echo "000")"
    if [ "${STATUS}" = "200" ]; then
      break
    fi
    sleep 2
  done
  echo "GET ${path} -> HTTP ${STATUS}: $(cat /tmp/gitlee_health.json 2>/dev/null || true)"
  if [ "${STATUS}" != "200" ]; then
    echo "ERROR: Health probe ${path} failed (HTTP ${STATUS})." >&2
    exit 1
  fi
done
rm -f /tmp/gitlee_health.json

if [ -n "${EXTERNAL_BASE}" ]; then
  EXT_URL="${EXTERNAL_BASE%/}/api/v1/health"
  EXT_STATUS="$(curl -sS -o /tmp/gitlee_ext_health.json -w "%{http_code}" --max-time 10 "${EXT_URL}" || echo "000")"
  echo "GET ${EXT_URL} -> HTTP ${EXT_STATUS}: $(cat /tmp/gitlee_ext_health.json 2>/dev/null || true)"
  rm -f /tmp/gitlee_ext_health.json
  if [ "${EXT_STATUS}" != "200" ]; then
    echo "ERROR: External health probe failed (HTTP ${EXT_STATUS})." >&2
    exit 1
  fi
fi

echo "=== Memory & Swap Snapshot ==="
free -h
