#!/bin/sh
# Contenedor "cron": sincroniza Codeforces cada SYNC_INTERVALO_SEGUNDOS (10 min por defecto).
# Al arrancar y luego una vez al día hace la descarga completa (--completo).
# Si una corrida falla, se registra y se sigue con la siguiente; los datos guardados se conservan.

INTERVALO="${SYNC_INTERVALO_SEGUNDOS:-600}"
CADA_COMPLETA=$(( 86400 / INTERVALO ))
[ "$CADA_COMPLETA" -lt 1 ] && CADA_COMPLETA=1

# Terminar limpio con `docker compose stop` (SIGTERM) en lugar de esperar al SIGKILL.
trap 'echo "Deteniendo sincronización."; exit 0' TERM INT

i=0
while true; do
  if [ $(( i % CADA_COMPLETA )) -eq 0 ]; then
    echo "[$(date -u '+%F %T') UTC] sync_codeforces --completo"
    python manage.py sync_codeforces --completo || echo "La sincronización falló (se reintenta en ${INTERVALO}s)."
  else
    echo "[$(date -u '+%F %T') UTC] sync_codeforces"
    python manage.py sync_codeforces || echo "La sincronización falló (se reintenta en ${INTERVALO}s)."
  fi
  i=$(( i + 1 ))
  sleep "$INTERVALO" &
  wait $!
done
