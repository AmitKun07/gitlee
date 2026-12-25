#!/usr/bin/env bash
set -euo pipefail

# Idempotent Oracle Cloud VM bootstrap for Gitlee (Ubuntu 24.04 / 1 GB RAM / VM.Standard.E2.1.Micro)
# Installs ONLY native Python virtualenv runtime dependencies + Nginx (NO local Postgres, NO Redis, NO Docker).
# Never modifies other existing projects or overwrites /etc/gitlee/.env.production.

APP_DIR="${GITLEE_APP_DIR:-/opt/gitlee}"
CONFIG_DIR="${GITLEE_CONFIG_DIR:-/etc/gitlee}"
SERVICE_USER="${GITLEE_SERVICE_USER:-gitlee}"
SWAP_SIZE_GB="${GITLEE_SWAP_SIZE_GB:-2}"
REPO_URL="${GITLEE_REPO_URL:-https://github.com/AmitKun07/gitlee.git}"

if [ "$(id -u)" -ne 0 ]; then
  echo "ERROR: Please run setup_oracle_vm.sh with sudo/root privileges." >&2
  exit 1
fi

echo "=== [1/7] Inspecting Host OS, CPU, RAM, and Disk ==="
if [ -f /etc/os-release ]; then
  . /etc/os-release
  echo "OS: ${PRETTY_NAME:-unknown}"
fi
nproc
free -h
df -h /

echo "=== [2/7] Configuring Idempotent ${SWAP_SIZE_GB}G Swap ==="
if swapon --show | grep -q '/swapfile'; then
  echo "Swap /swapfile is already active."
elif [ -f /swapfile ]; then
  echo "Existing /swapfile found; activating safely."
  chmod 600 /swapfile
  mkswap /swapfile >/dev/null 2>&1 || true
  swapon /swapfile
else
  echo "Creating ${SWAP_SIZE_GB}G swap file at /swapfile..."
  fallocate -l "${SWAP_SIZE_GB}G" /swapfile || dd if=/dev/zero of=/swapfile bs=1M count=$((SWAP_SIZE_GB * 1024)) status=progress
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
fi

if ! grep -q '^/swapfile ' /etc/fstab; then
  echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

cat > /etc/sysctl.d/99-gitlee.conf <<'EOF'
vm.swappiness=20
vm.vfs_cache_pressure=50
EOF
sysctl -p /etc/sysctl.d/99-gitlee.conf >/dev/null
free -h

echo "=== [3/7] Installing Missing Native Runtime Packages ==="
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
MISSING_PKGS=()
for pkg in git curl ca-certificates nginx python3 python3-venv python3-dev build-essential; do
  if ! dpkg -s "$pkg" >/dev/null 2>&1; then
    MISSING_PKGS+=("$pkg")
  fi
done
if [ "${#MISSING_PKGS[@]}" -gt 0 ]; then
  apt-get install -y "${MISSING_PKGS[@]}"
else
  echo "All required OS packages are already installed."
fi

echo "=== [4/7] Creating Non-Root Service User (${SERVICE_USER}) ==="
if ! id "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --create-home --home-dir "/home/${SERVICE_USER}" --shell /usr/sbin/nologin "$SERVICE_USER"
  echo "Created system user '${SERVICE_USER}'."
else
  echo "System user '${SERVICE_USER}' already exists."
fi

echo "=== [5/7] Creating Isolated Directories (${APP_DIR}, ${CONFIG_DIR}) ==="
mkdir -p "${APP_DIR}" "${APP_DIR}/logs" "${CONFIG_DIR}"
chown -R "${SERVICE_USER}:${SERVICE_USER}" "${APP_DIR}"
chown root:"${SERVICE_USER}" "${CONFIG_DIR}"
chmod 750 "${CONFIG_DIR}"

if [ ! -d "${APP_DIR}/.git" ]; then
  if [ -n "$(ls -A "${APP_DIR}" --ignore=logs 2>/dev/null || true)" ]; then
    echo "WARNING: ${APP_DIR} is not empty and not a git repo; skipping clone." >&2
  else
    sudo -u "${SERVICE_USER}" git clone "${REPO_URL}" "${APP_DIR}"
  fi
else
  echo "Repository already present at ${APP_DIR}."
fi

echo "=== [6/7] Checking Production Environment File ==="
ENV_FILE="${CONFIG_DIR}/.env.production"
if [ ! -f "${ENV_FILE}" ]; then
  if [ -f "${APP_DIR}/.env.production.example" ]; then
    cp "${APP_DIR}/.env.production.example" "${ENV_FILE}"
    chown root:"${SERVICE_USER}" "${ENV_FILE}"
    chmod 640 "${ENV_FILE}"
    echo "Created template ${ENV_FILE} (mode 640 root:${SERVICE_USER})."
    echo "IMPORTANT: Edit ${ENV_FILE} with real Neon, Upstash, CORS_ORIGINS, GITHUB_TOKEN, and maintenance secrets before running deploy_oracle.sh."
  else
    echo "WARNING: ${APP_DIR}/.env.production.example not found yet." >&2
  fi
else
  chown root:"${SERVICE_USER}" "${ENV_FILE}"
  chmod 640 "${ENV_FILE}"
  echo "Preserved existing ${ENV_FILE} cleanly (mode 640 root:${SERVICE_USER})."
fi

echo "=== [7/7] Backing Up Any Existing Gitlee Nginx / Systemd Configs ==="
BACKUP_DIR="${APP_DIR}/backups/$(date +%Y%m%d_%H%M%S)"
mkdir -p "${BACKUP_DIR}"
for existing in /etc/nginx/sites-available/gitlee.conf /etc/systemd/system/gitlee-api.service /etc/systemd/system/gitlee-worker.service; do
  if [ -f "$existing" ]; then
    cp "$existing" "${BACKUP_DIR}/"
    echo "Backed up $existing -> ${BACKUP_DIR}/"
  fi
done

echo "Oracle VM bootstrap complete."
