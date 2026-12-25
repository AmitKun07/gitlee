#!/usr/bin/env bash
set -euo pipefail

# Idempotent, non-destructive Gitlee backend & Celery worker deployment script for Oracle VM.
# Usage:
#   sudo bash /opt/gitlee/scripts/deploy_oracle.sh [--ref origin/main] [--run-migrations]
# Notes:
# - Never overwrites /etc/gitlee/.env.production.
# - Never runs git reset --hard or git clean -fd.
# - Never runs Alembic production migrations unless BOTH --run-migrations and
#   GITLEE_ALLOW_PRODUCTION_MIGRATION=true are explicitly provided.

APP_DIR="${GITLEE_APP_DIR:-/opt/gitlee}"
BACKEND_DIR="${APP_DIR}/backend"
VENV_DIR="${BACKEND_DIR}/.venv"
ENV_FILE="${GITLEE_ENV_FILE:-/etc/gitlee/.env.production}"
SERVICE_USER="${GITLEE_SERVICE_USER:-gitlee}"
TARGET_REF="origin/main"
RUN_MIGRATIONS="false"

while [ "$#" -gt 0 ]; do
  case "$1" in
    --ref)
      TARGET_REF="${2:-}"
      shift 2
      ;;
    --run-migrations)
      RUN_MIGRATIONS="true"
      shift
      ;;
    *)
      echo "ERROR: Unknown argument '$1'" >&2
      exit 1
      ;;
  esac
done

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Please run deploy_oracle.sh with sudo/root privileges." >&2
  exit 1
fi

echo "=== [1/10] Validating System Prerequisites & Env File ==="
for cmd in git python3 nginx systemctl; do
  if ! command -v "$cmd" >/dev/null 2>&1; then
    echo "ERROR: Required command '$cmd' is missing. Run setup_oracle_vm.sh first." >&2
    exit 1
  fi
done

if [ ! -f "${ENV_FILE}" ]; then
  echo "ERROR: Production env file '${ENV_FILE}' does not exist." >&2
  exit 1
fi
chown root:"${SERVICE_USER}" "${ENV_FILE}"
chmod 640 "${ENV_FILE}"

mkdir -p "${APP_DIR}/logs" "${APP_DIR}/backups"
chown -R "${SERVICE_USER}:${SERVICE_USER}" "${APP_DIR}"

echo "=== [2/10] Recording Rollback Checkpoint & Updating Repository ==="
cd "${APP_DIR}"
if ! sudo -u "${SERVICE_USER}" git diff --quiet || ! sudo -u "${SERVICE_USER}" git diff --cached --quiet; then
  echo "ERROR: Uncommitted local changes exist in ${APP_DIR}. Aborting safe deployment." >&2
  exit 1
fi

PREV_SHA="$(sudo -u "${SERVICE_USER}" git rev-parse HEAD)"
echo "${PREV_SHA}" > "${APP_DIR}/.last_good_sha"
chown "${SERVICE_USER}:${SERVICE_USER}" "${APP_DIR}/.last_good_sha"
echo "Previous commit saved for rollback: ${PREV_SHA}"

sudo -u "${SERVICE_USER}" git fetch --tags origin
if [[ "${TARGET_REF}" == origin/* ]]; then
  sudo -u "${SERVICE_USER}" git merge --ff-only "${TARGET_REF}"
else
  sudo -u "${SERVICE_USER}" git checkout "${TARGET_REF}"
fi
NEW_SHA="$(sudo -u "${SERVICE_USER}" git rev-parse HEAD)"
echo "Checked out target commit: ${NEW_SHA}"

echo "=== [3/10] Installing Python Virtualenv Dependencies ==="
if [ ! -d "${VENV_DIR}" ]; then
  sudo -u "${SERVICE_USER}" python3 -m venv "${VENV_DIR}"
fi
sudo -u "${SERVICE_USER}" "${VENV_DIR}/bin/pip" install --upgrade pip --quiet
sudo -u "${SERVICE_USER}" "${VENV_DIR}/bin/pip" install -r "${BACKEND_DIR}/requirements.txt" --quiet

echo "=== [4/10] Running Pre-Deployment Configuration & Connectivity Diagnostics ==="
cd "${BACKEND_DIR}"
sudo -u "${SERVICE_USER}" env GITLEE_ENV=production GITLEE_ENV_FILE="${ENV_FILE}" \
  "${VENV_DIR}/bin/python" -m app.scripts.check_environment

echo "=== [5/10] Checking Alembic Migration Status ==="
sudo -u "${SERVICE_USER}" env GITLEE_ENV=production GITLEE_ENV_FILE="${ENV_FILE}" \
  "${VENV_DIR}/bin/alembic" current || true
sudo -u "${SERVICE_USER}" env GITLEE_ENV=production GITLEE_ENV_FILE="${ENV_FILE}" \
  "${VENV_DIR}/bin/alembic" heads

if [ "${RUN_MIGRATIONS}" = "true" ]; then
  if [ "${GITLEE_ALLOW_PRODUCTION_MIGRATION:-false}" != "true" ]; then
    echo "ERROR: --run-migrations requires GITLEE_ALLOW_PRODUCTION_MIGRATION=true." >&2
    exit 1
  fi
  echo "Applying approved Alembic migrations..."
  sudo -u "${SERVICE_USER}" env GITLEE_ENV=production GITLEE_ENV_FILE="${ENV_FILE}" GITLEE_ALLOW_PRODUCTION_MIGRATION=true \
    "${VENV_DIR}/bin/alembic" upgrade head
fi

echo "=== [6/10] Backing Up & Updating Systemd Units ==="
BACKUP_DIR="${APP_DIR}/backups/$(date +%Y%m%d_%H%M%S)"
mkdir -p "${BACKUP_DIR}"
for unit in gitlee-api.service gitlee-worker.service; do
  if [ -f "/etc/systemd/system/${unit}" ]; then
    cp "/etc/systemd/system/${unit}" "${BACKUP_DIR}/"
  fi
  cp "${APP_DIR}/infrastructure/systemd/${unit}" "/etc/systemd/system/${unit}"
done
systemctl daemon-reload
systemctl enable gitlee-api.service gitlee-worker.service

echo "=== [7/10] Restarting Gitlee API & Worker Services ==="
systemctl restart gitlee-api.service
systemctl restart gitlee-worker.service

echo "=== [8/10] Validating & Reloading Nginx (If Configured) ==="
if [ -f /etc/nginx/sites-enabled/gitlee.conf ] || [ -f /etc/nginx/sites-available/gitlee.conf ]; then
  nginx -t
  systemctl reload nginx
else
  echo "Note: Nginx site config not yet installed at /etc/nginx/sites-available/gitlee.conf (skipping Nginx reload)."
fi

echo "=== [9/10] Running Health Verification ==="
bash "${APP_DIR}/scripts/health_check.sh"

echo "=== [10/10] Service Status & Recent Redacted Logs ==="
systemctl --no-pager --full status gitlee-api.service gitlee-worker.service || true
journalctl -u gitlee-api.service -u gitlee-worker.service -n 20 --no-pager || true
echo "Deployment complete (commit ${NEW_SHA})."
