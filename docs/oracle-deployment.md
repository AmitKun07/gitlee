# Gitlee Backend Deployment Guide — Oracle Cloud (`VM.Standard.E2.1.Micro`)

This guide covers deploying the **FastAPI backend** and optional **1-worker Celery container** onto an **Oracle Cloud Always Free `VM.Standard.E2.1.Micro` (1 GB RAM / 1/8 OCPU)** running Ubuntu 22.04/24.04 LTS (adapt `dnf` cleanly if using Oracle Linux).

---

## 1. Prerequisites Before VM Setup
1. **Vercel Frontend** URL provisioned (temporary `*.vercel.app` or final `https://app.example.com`).
2. **Neon PostgreSQL 17** pooled + direct URLs (`docs/neon-setup.md`).
3. **Upstash Redis TLS** URL (`docs/upstash-setup.md`).
4. **Cloudflare Origin CA certificate** (or Certbot TLS certificate) for `api.example.com`.

---

## 2. Provision Swap Memory (Mandatory on 1 GB RAM)

SSH into the Oracle VM and create a **2 GB swap file**:

```bash
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
sudo sysctl vm.swappiness=20
echo 'vm.swappiness=20' | sudo tee -a /etc/sysctl.d/99-gitlee.conf
free -h
```

---

## 3. Install Docker Engine, Compose Plugin & Nginx

```bash
sudo apt-get update && sudo apt-get install -y ca-certificates curl gnupg nginx ufw
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
sudo chmod a+r /etc/apt/keyrings/docker.gpg
echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt-get update && sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker "$USER"
```

Verify installation after re-logging in:
```bash
docker compose version
```

---

## 4. Oracle Cloud Security List + Host Firewall (`ufw`)

1. **Oracle Cloud VCN Security List (Ingress Rules):**
   - Allow `TCP/22` (SSH) **strictly from your admin IP / CIDR** (`0.0.0.0/0` discouraged).
   - Allow `TCP/443` (HTTPS) **strictly from Cloudflare IPv4/IPv6 ranges** (see `docs/cloudflare-setup.md`).
   - Allow `TCP/80` only if HTTP->HTTPS redirect at origin is needed (also restrict to Cloudflare IPs).
   - **Never open ports `8000`, `3000`, `5432`, or `6379` in the VCN Security List.**
2. **Oracle Host `iptables` / `ufw`:**
   Oracle Ubuntu images often ship with restrictive default `iptables` rules alongside `ufw`. Keep SSH (`22`) and HTTPS (`443`) allowed safely before enabling any firewall so you never lock out SSH.

---

## 5. Prepare `/opt/gitlee` & Environment Secrets

```bash
sudo mkdir -p /opt/gitlee
sudo chown "$USER":"$USER" /opt/gitlee
git clone https://github.com/<OWNER>/gitlee.git /opt/gitlee
cd /opt/gitlee
cp .env.production.example /opt/gitlee/.env
chmod 600 /opt/gitlee/.env
```

Edit `/opt/gitlee/.env` with your **real Neon, Upstash, GitHub Token, Maintenance Token, `CORS_ORIGINS`, and `GITLEE_BACKEND_IMAGE`** values (see `.env.production.example`).

---

## 6. Configure Nginx & Origin TLS Certificate

1. Save your Cloudflare Origin Certificate (`pem` and `key`) to `/etc/ssl/cloudflare/`:
   ```bash
   sudo mkdir -p /etc/ssl/cloudflare
   # Place api.example.com.pem and api.example.com.key with 600 permissions
   sudo chmod 600 /etc/ssl/cloudflare/api.example.com.key
   ```
2. Copy and update `server_name` inside `infrastructure/nginx/gitlee.conf`:
   ```bash
   sudo cp /opt/gitlee/infrastructure/nginx/gitlee.conf /etc/nginx/sites-available/gitlee.conf
   sudo sed -i 's/api.example.com/api.<YOUR_DOMAIN>/g' /etc/nginx/sites-available/gitlee.conf
   sudo ln -sf /etc/nginx/sites-available/gitlee.conf /etc/nginx/sites-enabled/gitlee.conf
   sudo rm -f /etc/nginx/sites-enabled/default
   sudo nginx -t
   sudo systemctl enable --now nginx
   sudo systemctl reload nginx
   ```

---

## 7. Pull Image, Run Migrations, & Install Systemd Service

*(Never run `docker compose build` on the 1 GB VM — pull the prebuilt GHCR image from `.github/workflows/cd.yml`.)*

```bash
cd /opt/gitlee
# 1. Authenticate to GHCR if package is private: docker login ghcr.io
docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file /opt/gitlee/.env pull backend

# 2. Run Alembic migrations safely against Neon direct endpoint (0001 -> 0008)
docker compose -f docker-compose.yml -f docker-compose.prod.yml --env-file /opt/gitlee/.env run --rm migrate

# 3. Install and enable Systemd unit
sudo cp /opt/gitlee/infrastructure/systemd/gitlee.service /etc/systemd/system/gitlee.service
sudo systemctl daemon-reload
sudo systemctl enable gitlee.service
sudo systemctl start gitlee.service
sudo systemctl status gitlee.service
```

---

## 8. Verify Deployment Health on Oracle

```bash
# Confirm ONLY backend (and optional worker when COMPOSE_PROFILES=worker) are running:
docker ps

# Local origin readiness (verifies Neon PostgreSQL + Upstash Redis TLS connectivity):
curl -fsS http://127.0.0.1:8000/health/ready
curl -fsS http://127.0.0.1:8000/api/v1/health

# Local metrics endpoint (blocked externally by Nginx):
curl -fsS http://127.0.0.1:8000/metrics | head -n 20
```

Expected: `postgres` and `redis` containers are **not** running on the VM, `frontend` is **not** running on the VM, and `/health/ready` returns `{"status":"ready", ... "database":{"status":"up"},"redis":{"status":"up"}}`.
