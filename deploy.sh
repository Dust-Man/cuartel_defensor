#!/usr/bin/env bash
# Actualiza el sitio en el servidor con un solo comando:  ./deploy.sh
# git pull → build → base de datos → migraciones → up → verificación de salud.
set -euo pipefail
cd "$(dirname "$0")"

[ -f .env ] || { echo "Falta .env (ver .env.example y DEPLOY.md)." >&2; exit 1; }
PUERTO="$(grep -E '^WEB_PORT=' .env | cut -d= -f2 || true)"
PUERTO="${PUERTO:-8001}"

echo "==> git pull"
git pull --ff-only

echo "==> Construyendo imagen"
docker compose build

echo "==> Base de datos"
docker compose up -d db

echo "==> Migraciones"
docker compose run --rm web python manage.py migrate --noinput

echo "==> Levantando servicios"
docker compose up -d --remove-orphans

echo "==> Verificando salud en http://127.0.0.1:${PUERTO}/health/"
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PUERTO}/health/" >/dev/null 2>&1; then
    echo "OK: el sitio responde."
    docker compose ps
    exit 0
  fi
  sleep 2
done

echo "ERROR: el sitio no respondió en 60 s. Últimos logs:" >&2
docker compose logs --tail=60 web >&2
exit 1
