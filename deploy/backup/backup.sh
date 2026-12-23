#!/usr/bin/env bash
set -euo pipefail

# Nightly backup script for Poshan Drishti (MySQL dump + MinIO mirror + optional off-site rclone)
# Schedule via cron on VPS, e.g.:
#   0 2 * * * /opt/poshan-drishti-backend-api/deploy/backup/backup.sh >> /var/log/poshan-backup.log 2>&1

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ENV_FILE="${PROJECT_DIR}/.env"

if [[ -f "${ENV_FILE}" ]]; then
  set -a
  source "${ENV_FILE}"
  set +a
fi

BACKUP_ROOT="${BACKUP_ROOT:-/var/backups/ap-govt-data-collection}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
DATE_TAG="$(date -u +%Y%m%d_%H%M%S)"
DB_BACKUP_DIR="${BACKUP_ROOT}/mysql"
MINIO_BACKUP_DIR="${BACKUP_ROOT}/minio"

mkdir -p "${DB_BACKUP_DIR}" "${MINIO_BACKUP_DIR}"

echo "[$(date -u)] Starting MySQL backup..."
docker exec ap-govt-data-collection-mysql \
  mysqldump --single-transaction --routines --triggers \
  -u root -p"${MYSQL_ROOT_PASSWORD}" "${DB_NAME}" \
  | gzip -9 > "${DB_BACKUP_DIR}/${DB_NAME}_${DATE_TAG}.sql.gz"

echo "[$(date -u)] Starting MinIO bucket mirror..."
DOCKER_NET="$(docker inspect -f '{{range $k,$v := .NetworkSettings.Networks}}{{$k}}{{end}}' ap-govt-data-collection-minio)"
docker run --rm \
  --network "${DOCKER_NET}" \
  -v "${MINIO_BACKUP_DIR}:/backup" \
  -e "MC_HOST_local=http://${MINIO_ROOT_USER}:${MINIO_ROOT_PASSWORD}@ap-govt-data-collection-minio:9000" \
  minio/mc:RELEASE.2025-02-21T16-00-46Z \
  mirror --overwrite "local/${S3_BUCKET}" "/backup/${S3_BUCKET}"

# Prune old local SQL dumps
find "${DB_BACKUP_DIR}" -name "*.sql.gz" -type f -mtime +"${RETENTION_DAYS}" -delete

# Optional off-site sync (recommended for 3-2-1 disaster recovery)
if [[ -n "${RCLONE_REMOTE:-}" ]]; then
  echo "[$(date -u)] Syncing backups off-site to ${RCLONE_REMOTE}..."
  rclone sync "${DB_BACKUP_DIR}" "${RCLONE_REMOTE}/mysql"
  rclone sync "${MINIO_BACKUP_DIR}" "${RCLONE_REMOTE}/minio"
fi

echo "[$(date -u)] Backup completed successfully."
