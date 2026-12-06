#!/usr/bin/env bash
# ==============================================================================
# Script de Backup Automatizado do FindLogV2 (PostgreSQL + /app/media)
# Uso: ./deploy/backup.sh
# Cron diário recomendado (02:00):
#   0 2 * * * cd /caminho/para/findlogv2 && ./deploy/backup.sh >> /var/log/findlog_backup.log 2>&1
# ==============================================================================
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
cd "$PROJECT_DIR"

if [ -f ".env" ]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
fi

TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
BACKUP_ROOT="${BACKUP_DIR:-$PROJECT_DIR/backups}"
TARGET_DIR="$BACKUP_ROOT/$TIMESTAMP"
RETENTION_DAYS="${RETENTION_DAYS:-30}"

DB_NAME="${POSTGRES_DB:-${DB_NAME:-findlog}}"
DB_USER="${POSTGRES_USER:-${DB_USER:-findlog_user}}"

mkdir -p "$TARGET_DIR"

echo "[$(date -Iseconds)] Iniciando backup do FindLogV2 em $TARGET_DIR..."

# 1. Dump compactado do PostgreSQL via container db
DB_DUMP_FILE="$TARGET_DIR/db_${DB_NAME}_${TIMESTAMP}.sql.gz"
docker compose exec -T db pg_dump -U "$DB_USER" -d "$DB_NAME" --no-owner --no-acl | gzip -9 > "$DB_DUMP_FILE"

# 2. Backup compactado do volume de mídia (/app/media)
MEDIA_ARCHIVE_FILE="$TARGET_DIR/media_${TIMESTAMP}.tar.gz"
docker compose exec -T web tar -czf - -C /app media > "$MEDIA_ARCHIVE_FILE"

# 3. Criptografia opcional com AES-256-CBC caso BACKUP_ENCRYPTION_KEY esteja definida no .env
if [ -n "${BACKUP_ENCRYPTION_KEY:-}" ]; then
    if ! command -v openssl >/dev/null 2>&1; then
        echo "ERRO: openssl não encontrado para criptografar os arquivos de backup." >&2
        exit 1
    fi

    echo "[$(date -Iseconds)] Criptografando arquivos de backup com AES-256-CBC..."
    openssl enc -aes-256-cbc -salt -pbkdf2 -pass env:BACKUP_ENCRYPTION_KEY -in "$DB_DUMP_FILE" -out "${DB_DUMP_FILE}.enc"
    openssl enc -aes-256-cbc -salt -pbkdf2 -pass env:BACKUP_ENCRYPTION_KEY -in "$MEDIA_ARCHIVE_FILE" -out "${MEDIA_ARCHIVE_FILE}.enc"
    rm -f "$DB_DUMP_FILE" "$MEDIA_ARCHIVE_FILE"
fi

# 4. Retenção automática (remove backups mais antigos que RETENTION_DAYS dias)
if [ -d "$BACKUP_ROOT" ]; then
    find "$BACKUP_ROOT" -mindepth 1 -maxdepth 1 -type d -mtime +"$RETENTION_DAYS" -exec rm -rf {} +
fi

echo "[$(date -Iseconds)] Backup concluído com sucesso em: $TARGET_DIR"
