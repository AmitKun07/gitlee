#!/usr/bin/env bash
set -euo pipefail

# Safe rollback script for Oracle VM Gitlee deployment.
# Reverts code cleanly to the last recorded good SHA (or supplied commit SHA), reinstalls dependencies,
# restarts gitlee-api and gitlee-worker, and runs health checks.
# Never resets/drops production database tables or overwrites /etc/gitlee/.env.production.

APP_DIR="${GITLEE_APP_DIR:-/opt/gitlee}"
BACKEND_DIR="${APP_DIR}/backend"
VENV_DIR="${BACKEND_DIR}/.venv"
SERVICE_USER="${GITLEE_SERVICE_USER:-gitlee}"
TARGET_SHA="${1:-}"

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Please run rollback.sh with sudo/root privileges." >&2
  exit 1
fi

if [ -z "${TARGET_SHA}" ]; then
  if [ -f "${APP_DIR}/.last_good_sha" ]; then
    TARGET_SHA="$(cat "${APP_DIR}/.last_good_sha" | tr -d '[:space:]')"
  else
    echo "ERROR: No target SHA supplied and ${APP_DIR}/.last_good_sha does not exist." >&2
    exit 1
  fi
fi

cd "${APP_DIR}"
if ! sudo -u "${SERVICE_USER}" git diff --quiet || ! sudo -u "${SERVICE_USER}" git diff --cached --quiet; then
  echo "ERROR: Uncommitted local changes exist in ${APP_DIR}. Refusing unsafe rollback." >&2
  exit 1
fi

CURRENT_SHA="$(sudo -u "${SERVICE_USER}" git rev-parse HEAD)"
echo "Rolling back Gitlee from ${CURRENT_SHA} to ${TARGET_SHA}..."

sudo -u "${SERVICE_USER}" git fetch --tags origin
sudo -u "${SERVICE_USER}" git checkout "${TARGET_SHA}"

echo "Syncing Python dependencies for rolled-back commit..."
sudo -u "${SERVICE_USER}" "${VENV_DIR}/bin/pip" install -r "${BACKEND_DIR}/requirements.txt" --quiet

systemctl restart gitlee-api.service
systemctl restart gitlee-worker.service

bash "${APP_DIR}/scripts/health_check.sh"

echo "Rollback to ${TARGET_SHA} succeeded."
echo "NOTE: If the reverted release included an Alembic schema migration, review docs/deployment/rollback-procedure.md before running any manual alembic downgrade."
