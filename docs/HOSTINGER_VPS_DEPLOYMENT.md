# Hostinger VPS Deployment Guide (MySQL + MinIO + Shared NGINX)

Complete, production-tested guide for deploying **AP Govt Field Data Collection Backend (`ap-govt-data-collection`)** on a **Hostinger KVM 4 VPS (4 vCPU, 16 GB RAM, 200 GB NVMe SSD, Ubuntu 22.04 LTS)** alongside the existing **PediaMorph AI (`pediamorph-ai.tech`)** application — with zero conflicts and zero downtime.

---

## 1. Architecture Overview

Both applications share the same public VPS IP and existing `poshan_nginx` reverse proxy, while remaining completely isolated in containers, networks, databases, storage paths, and routes.

```text
                       Internet (Mobile Apps / Admin)
                                    │
                            HTTPS (443) / HTTP (80)
                                    ▼
                 Existing `poshan_nginx` (zero downtime)
                                    │
          ┌─────────────────────────┴──────────────────────────┐
          │                                                    │
          ▼  / , /api/v1/admin/export/ , /audit_logs/          ▼  /ap-govt-data-collection/
  Existing App (`poshan_web:8000`)                    `ap-govt-data-collection-api:5000`
  (FastAPI + Celery + Redis + Postgres)               (Flask + Gunicorn, ProxyFix)
  (untouched!)                                                 │
                                                 `ap_govt_data_collection_internal`
                                                               │
                                               ┌───────────────┴───────────────┐
                                               ▼                               ▼
                                `ap-govt-data-collection-mysql`  `ap-govt-data-collection-minio`
                                (MySQL 8.0, internal only)       (S3 API: internal 9000,
                                                                  Console: 127.0.0.1:9001)
                                               │                               │
                                               ▼                               ▼
                         /srv/ap-govt-data-collection/data/mysql   /srv/ap-govt-data-collection/data/minio
```

### Isolation Summary (Zero Conflict with Existing App)

| Resource | Existing App (`pediamorph-ai.tech`) | New App (`ap-govt-data-collection`) |
|---|---|---|
| Project Directory | `/root/child-malnutrition-classification-production` | `/opt/ap-govt-data-collection/AP-govt-field-data-collection-backend-MinIO` |
| Containers | `poshan_*` | `ap-govt-data-collection-*` |
| Public Ports | `80`, `443`, `8000`, `5555`, `8888` | None (reuses `poshan_nginx`) |
| Localhost Ports | `127.0.0.1:5432`, `127.0.0.1:6379` | `127.0.0.1:5000` (API), `127.0.0.1:9001` (MinIO Console) |
| Database | `poshan_postgres` (PostgreSQL 15) | `ap-govt-data-collection-mysql` (MySQL 8.0) |
| Storage | `/var/lib/poshan_data/{postgres,redis,photos,audit_logs}` | `/srv/ap-govt-data-collection/data/{mysql,minio}` |
| URL Prefix | `/` | `/ap-govt-data-collection/` |
| Shared Network | `production_poshan_network` | Joins via `PROXY_NETWORK_NAME` |

> **Why `pgsty/minio` and `pgsty/mc`?**  
> Official `minio/minio` and `minio/mc` images were removed from Docker Hub (`pull access denied`). `docker-compose.yml` and `deploy/backup/backup.sh` use the publicly available drop-in replacements `pgsty/minio:latest` and `pgsty/mc:latest`, verified end-to-end with `boto3`, bucket versioning, and scoped IAM policies.

---

## 2. Resource Budget & Dynamic Storage

| Service | RAM Limit (`deploy.resources.limits`) | Disk Storage | Notes |
|---|---|---|---|
| `ap-govt-data-collection-api` | `1G` (1.5 vCPU) | ~0 MB (stateless) | 3 Gunicorn workers × 2 gthread threads |
| `ap-govt-data-collection-mysql` | `3G` (1.0 vCPU) | **100% Dynamic** | `--innodb-buffer-pool-size=2G` |
| `ap-govt-data-collection-minio` | `2G` (1.0 vCPU) | **100% Dynamic** | Typically ~150–400 MB idle; up to 2 GB cap |
| **Stack Max Total** | **6 GB RAM** | Shared 200 GB NVMe | Leaves ~10 GB RAM for OS + existing app |

- **Disk grows automatically** as records and photos are uploaded — there is **no fixed disk quota** on `/srv/ap-govt-data-collection/data/minio`.
- **RAM limits are safety caps**, not pre-allocated storage, preventing a spike from starving `pediamorph-ai.tech`.
- **Persistence guarantee:** Both MySQL and MinIO use host bind mounts **outside** the Git repository. Rebuilding code, deleting containers, `docker compose down -v`, or `docker volume prune` will **never** delete your data.
- **MinIO `init.sh` safety:** Uses `mc mb --ignore-existing` and enables object versioning (`mc version enable`), so re-running never wipes existing objects.

---

## 3. Production Deployment on Hostinger VPS

### Step 1: Check VPS Headroom & Existing NGINX Network
```bash
ssh root@<YOUR_VPS_IP>
free -h
df -h /
docker stats --no-stream
docker inspect poshan_nginx --format '{{range $k,$v := .NetworkSettings.Networks}}{{$k}} {{end}}'
```
Note the printed network name (for example: `production_poshan_network`).

### Step 2: Clone Repository into an Isolated Directory
```bash
sudo mkdir -p /opt/ap-govt-data-collection
cd /opt/ap-govt-data-collection
git clone https://github.com/LearnCodeWithRam/AP-govt-field-data-collection-backend-MinIO.git
cd AP-govt-field-data-collection-backend-MinIO
```

### Step 3: Create Persistent Storage Directories & Set Script Permissions
```bash
sudo mkdir -p /srv/ap-govt-data-collection/data/mysql /srv/ap-govt-data-collection/data/minio
chmod +x deploy/minio/init.sh deploy/backup/backup.sh
```

### Step 4: Generate Secrets & Create Production `.env`
Generate 5 unique, shell-safe secrets:
```bash
for i in 1 2 3 4 5; do echo "SECRET_$i=$(python3 -c 'import secrets; print(secrets.token_hex(24))')"; done
```
> Never commit `.env` to Git and never paste unmasked secrets into chat or logs.

Create `.env`:
```bash
nano .env
```
Paste this template, replacing `<NETWORK_NAME>` and `<SECRET_1..5>`:
```env
# --- Database (MySQL - self-hosted in Docker) ---
DB_HOST=ap-govt-data-collection-mysql
DB_PORT=3306
DB_NAME=ap_govt_data_collection_db
DB_USER=ap_govt_user
DB_PASS=<SECRET_1>
MYSQL_ROOT_PASSWORD=<SECRET_2>

# --- Flask API ---
AP_GOVT_DATA_COLLECTION_API_KEY=<SECRET_3>
FLASK_DEBUG=False
PORT=5000
MAX_IMAGE_SIZE_MB=16
MAX_CONTENT_LENGTH_MB=85
MAX_IMAGES_PER_RECORD=5
LOG_TO_FILE=false

# --- MinIO (S3-compatible object storage) ---
S3_ENDPOINT_URL=http://ap-govt-data-collection-minio:9000
S3_REGION=us-east-1
S3_BUCKET=ap-govt-data-collection-images
S3_ADDRESSING_STYLE=path
S3_ACCESS_KEY_ID=ap_govt_app_user
S3_SECRET_ACCESS_KEY=<SECRET_4>

# --- MinIO Admin (root) credentials ---
MINIO_ROOT_USER=apgovt_minio_admin
MINIO_ROOT_PASSWORD=<SECRET_5>

# --- Existing NGINX Docker network ---
PROXY_NETWORK_NAME=<NETWORK_NAME>

# --- Persistent Linux host directories (outside git repo) ---
MYSQL_DATA_DIR=/srv/ap-govt-data-collection/data/mysql
MINIO_DATA_DIR=/srv/ap-govt-data-collection/data/minio

# --- Optional off-site backup (rclone remote, e.g., r2:ap-govt-backups) ---
RCLONE_REMOTE=
BACKUP_RETENTION_DAYS=14
```
Save (`Ctrl+O`, `Enter`, `Ctrl+X`), then lock permissions:
```bash
chmod 600 .env
```
*(Keep `<SECRET_3>` securely — clients must send it as header `ap-govt-data-collection-API-Key`.)*

### Step 5: Build & Start the Stack
```bash
docker compose up -d --build
docker compose ps
```
Expected status:
- `ap-govt-data-collection-mysql` → `Up ... (healthy)`
- `ap-govt-data-collection-minio` → `Up ... (healthy)`
- `ap-govt-data-collection-minio-init` → `Exited (0)` *(one-shot bucket & IAM policy setup)*
- `ap-govt-data-collection-api` → `Up ... (healthy)`

Smoke test locally before modifying NGINX:
```bash
curl -i http://127.0.0.1:5000/health
```
Expected response (`200 OK`):
```json
{"database":"connected","status":"healthy","storage":"connected","timestamp":"..."}
```

### Step 6: Safely Update Existing `poshan_nginx` (Zero Downtime)
> **Important:** Copying the config file does **not** restart any container. `nginx -s reload` performs a graceful hot reload inside `poshan_nginx` — existing apps (`poshan_web`, `poshan_celery_worker`, `poshan_postgres`, `poshan_redis`) are **never stopped or restarted**. Use `cp` (not `mv`) so Docker's single-file bind-mount inode stays intact.

```bash
# 1. Locate exact host path of existing nginx.conf
NGINX_CONF=$(docker inspect poshan_nginx --format '{{range .Mounts}}{{if eq .Destination "/etc/nginx/nginx.conf"}}{{.Source}}{{end}}{{end}}')
echo "Existing nginx.conf is at: $NGINX_CONF"

# 2. Create timestamped backup
cp "$NGINX_CONF" "${NGINX_CONF}.bak_$(date +%Y%m%d_%H%M%S)"
ls -la "${NGINX_CONF}"*

# 3. Verify only '+' additions for /ap-govt-data-collection (no existing routes deleted)
diff -u "$NGINX_CONF" deploy/nginx/nginx.conf

# 4. Copy updated config over (preserving bind-mount inode)
cp deploy/nginx/nginx.conf "$NGINX_CONF"

# 5. Test syntax BEFORE reloading
docker exec poshan_nginx nginx -t

# 6. Reload gracefully (only if nginx -t prints "syntax is ok" and "test is successful")
docker exec poshan_nginx nginx -s reload
```

#### Instant Rollback (if ever needed)
```bash
cp "${NGINX_CONF}.bak_<TIMESTAMP>" "$NGINX_CONF"
docker exec poshan_nginx nginx -t && docker exec poshan_nginx nginx -s reload
```

### Step 7: Verify Both Applications Over HTTPS
```bash
curl -i https://pediamorph-ai.tech/health
curl -i https://pediamorph-ai.tech/ap-govt-data-collection/health
```
Both should return `HTTP/2 200`.

### Step 8: Schedule Nightly Backups (Cron)
```bash
(crontab -l 2>/dev/null; echo "0 2 * * * /opt/ap-govt-data-collection/AP-govt-field-data-collection-backend-MinIO/deploy/backup/backup.sh >> /var/log/ap-govt-backup.log 2>&1") | crontab -
```

> **Disk-space watchout:** `backup.sh` mirrors MinIO locally to `/var/backups/ap-govt-data-collection/minio` on the **same 200 GB SSD**, which doubles disk usage. For true 3-2-1 disaster recovery without doubling local disk, configure `rclone` (Cloudflare R2 / Backblaze B2 / AWS S3) and set `RCLONE_REMOTE` in `.env`, plus keep Hostinger VPS backups enabled.

---

## 4. Production API Endpoints (Up to 5 Images per Record)

- **Base URL:** `https://pediamorph-ai.tech/ap-govt-data-collection`
- **Auth Header:** `ap-govt-data-collection-API-Key: <AP_GOVT_DATA_COLLECTION_API_KEY>`
- **Accepted image fields (1–5 images per request, configurable via `MAX_IMAGES_PER_RECORD`):**
  `photo_without_ruler_image1`, `photo_without_ruler_image2`, `photo_without_ruler_image3`,
  `photo_with_ruler_image1`, `photo_with_ruler_image2`, `photo_with_ruler_image3`
- **Limits:** **16 MB** per image, **85 MB** total request (`client_max_body_size 85M` in NGINX).
- **Metadata compatibility:** Accepts `oedema_checked_binary` as boolean (`true`/`false`), int (`0`/`1`), or string (`"0"`/`"1"`/`"true"`/`"false"`), numeric strings for `height_cm`/`weight_kg`/`muac_mm`, and optional `serial_number`.

| Method | Endpoint | Auth Required | Purpose |
|---|---|---|---|
| `GET` | `/health` | No | Checks MySQL + MinIO bucket connectivity |
| `POST` | `/api/v1/records/create-complete` | Yes | Upload metadata + 1–5 images in one request |
| `POST` | `/api/v1/records/sync-complete` | Yes | Offline-first mobile sync with `is_synced` flag (1–5 images) |
| `GET` | `/api/v1/records/status/<record_id>` (or `/api/v1/records/<record_id>/status`) | Yes | Check upload status & uploaded image list |
| `GET` | `/api/v1/records/download/all` | Yes | Unbuffered streaming ZIP (CSV + JSON + all images) |
| `DELETE` | `/api/v1/records/delete/<record_id>` (or `/api/v1/records/<record_id>`) | Yes | Delete record from MySQL & all images from MinIO |

### Example: Upload 5 Images in One Request
```bash
curl -X POST \
  -H "ap-govt-data-collection-API-Key: YOUR_API_KEY" \
  -F 'metadata={"timestamp":"2026-05-08T07:21:48.285952Z","age_month":46,"gender":"Male","height_cm":"98","weight_kg":"13","muac_mm":"155","oedema_checked_binary":"0","nutrition_status":"MAM","serial_number":"2854805021203"}' \
  -F "photo_without_ruler_image1=@/path/to/image1.jpg" \
  -F "photo_without_ruler_image2=@/path/to/image2.jpg" \
  -F "photo_without_ruler_image3=@/path/to/image3.jpg" \
  -F "photo_with_ruler_image1=@/path/to/image4.jpg" \
  -F "photo_with_ruler_image2=@/path/to/image5.jpg" \
  https://pediamorph-ai.tech/ap-govt-data-collection/api/v1/records/sync-complete
```

### Upgrading an Already-Running VPS Database to 5-Image Support
```bash
cd /opt/ap-govt-data-collection/AP-govt-field-data-collection-backend-MinIO
git pull

# 1. Run idempotent SQL migration (safe to run multiple times, preserves all data)
set -a && source .env && set +a
docker exec -i ap-govt-data-collection-mysql mysql -u root -p"$MYSQL_ROOT_PASSWORD" "$DB_NAME" < add_multi_image_columns.sql

# 2. Rebuild API container (data in /srv/ap-govt-data-collection/data/* is untouched)
docker compose up -d --build ap-govt-data-collection-api

# 3. Update NGINX client_max_body_size to 85M & gracefully reload
NGINX_CONF=/root/child-malnutrition-classification-production/production/nginx/nginx.conf
cp deploy/nginx/nginx.conf "$NGINX_CONF"
docker exec poshan_nginx nginx -t && docker exec poshan_nginx nginx -s reload
```

---

## 5. Local Testing (Windows PowerShell + Docker Desktop)

Before pushing changes to the VPS, you can test the complete stack locally:

```powershell
# 1. Start Docker Desktop, then create a local mock proxy network & host folders
docker network create local_proxy_net
mkdir C:\ap-govt-test-data\mysql, C:\ap-govt-test-data\minio

# 2. Create .env.local (gitignored) with PROXY_NETWORK_NAME=local_proxy_net,
#    MYSQL_DATA_DIR=C:/ap-govt-test-data/mysql, MINIO_DATA_DIR=C:/ap-govt-test-data/minio,
#    and local test credentials.

# 3. Build & start
docker compose --env-file .env.local up -d --build
docker compose --env-file .env.local ps

# 4. Health check
curl.exe http://localhost:5000/health

# 5. Persistence test (data survives container + volume removal)
docker compose --env-file .env.local down -v
docker compose --env-file .env.local up -d
```

---

## 6. Operations, Monitoring & Access

### MinIO Web Console (SSH Tunnel Only — Never Expose Port 9001 Publicly)
```bash
ssh -L 9001:127.0.0.1:9001 root@<YOUR_VPS_IP>
# Open http://localhost:9001 and sign in with MINIO_ROOT_USER / MINIO_ROOT_PASSWORD
```

### Monitoring Integration
- **Dozzle (`poshan_dozzle`):** Automatically detects and displays live logs & CPU/RAM metrics for all `ap-govt-data-collection-*` containers via `/var/run/docker.sock`.
- **Watchdog / Email Alerts:** Point your existing watchdog health check at `https://pediamorph-ai.tech/ap-govt-data-collection/health` (returns `200` healthy / `503` unhealthy) and alert when host disk usage crosses `75%–80%`.

### Common Maintenance Commands
```bash
# Check container health
docker compose ps

# Follow API logs
docker compose logs -f ap-govt-data-collection-api

# Update code and rebuild (data in /srv/ap-govt-data-collection/data/* is preserved)
git pull
docker compose up -d --build

# Check disk usage
df -h /
du -sh /srv/ap-govt-data-collection/data/*
```

### Security Checklist
- `.env` permissions set to `600` and never committed to Git.
- MySQL (`3306`) and MinIO API (`9000`) are internal Docker-network only — not exposed publicly.
- MinIO Console (`9001`) and Flask direct port (`5000`) bind strictly to `127.0.0.1`.
- MinIO bucket is **private** (`mc anonymous set none`), with a least-privilege app user (`ap_govt_app_user`).
- Consider restricting existing app ports `8000`, `8888` (Dozzle), and `5555` (Flower) via UFW or `127.0.0.1` binding.
