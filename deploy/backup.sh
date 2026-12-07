#!/usr/bin/env bash
# Respaldo de PostgreSQL de los Llaneros. Se instala como /usr/local/sbin/llaneros-backup
# y lo ejecuta /etc/cron.d/llaneros-backup una vez al día. Conserva los últimos 7 días.
set -euo pipefail
umask 077

DESTINO="/srv/backups/llaneros"
mkdir -p "$DESTINO"
ARCHIVO="$DESTINO/llaneros-$(date -u +%Y%m%d-%H%M%S).dump"

docker exec llaneros-db pg_dump -U llaneros -d llaneros --format=custom > "$ARCHIVO.tmp"
mv "$ARCHIVO.tmp" "$ARCHIVO"
find "$DESTINO" -name 'llaneros-*.dump' -mtime +6 -delete

echo "[$(date -u '+%F %T') UTC] Respaldo creado: $ARCHIVO ($(du -h "$ARCHIVO" | cut -f1))"
