# Despliegue en el VPS

El portal corre en **https://llaneros.chas.rocks**, en un VPS compartido (Ubuntu 24.04, `31.97.7.80`).
El servidor está pensado para alojar varios proyectos: Nginx en el host reparte el tráfico por
subdominio y cada proyecto vive en su propio directorio, con su propio Docker Compose y su propio
puerto en `127.0.0.1`.

## Arquitectura

```
Internet ──► :80 / :443  Nginx en el HOST (certbot / Let's Encrypt)
               │
               ├─ 00-default             dominios sin sitio → conexión cerrada (444)
               ├─ llaneros.chas.rocks ──► 127.0.0.1:8001
               │                            │  Docker Compose "llaneros"  (/srv/llaneros)
               │                            ├─ llaneros-web   Django + gunicorn (2 workers × 4 threads)
               │                            ├─ llaneros-cron  misma imagen: sync_codeforces cada 10 min
               │                            └─ llaneros-db    PostgreSQL 17, volumen llaneros-pgdata
               │                                              (sin puertos hacia el host)
               └─ (otros proyectos: otro archivo de sitio → otro puerto)
```

- **Nginx** está instalado en el host con apt. Cada sitio tiene su archivo en
  `/etc/nginx/sites-available/` y un symlink en `sites-enabled/`.
- **HTTPS:** certbot con el plugin de Nginx. La renovación es automática con el timer
  `certbot.timer` y HTTP redirige a HTTPS. La cuenta de Let's Encrypt está registrada con el correo
  del administrador, que recibe un aviso si algún certificado está por vencer.
- **HSTS:** un año (`SECURE_HSTS_SECONDS=31536000`), **sin** `includeSubDomains`, para no forzar
  HTTPS en otros subdominios de `chas.rocks`.
- **Estáticos:** los sirve WhiteNoise desde el contenedor, con hash en el nombre y caché larga.
  Nginx solo hace de proxy y no comparte volúmenes con el contenedor.
- **Contenedores:** todos usan `restart: unless-stopped` y rotación de logs (10 MB × 3). La app corre
  como usuario `app`, sin root.
- **Firewall:** `ufw` permite solo 22, 80 y 443. Docker puede saltarse ufw cuando publica puertos; por
  eso los contenedores **solo** se publican en `127.0.0.1`.
- **Usuario `deploy`:** es dueño de `/srv/llaneros` y está en el grupo `docker`. Ojo: estar en ese grupo
  equivale en la práctica a tener acceso de root.

### Puertos asignados en 127.0.0.1

| Puerto | Proyecto | Subdominio |
|---|---|---|
| 8001 | llaneros | llaneros.chas.rocks |
| 8002 | *(libre: siguiente proyecto)* | |

### Archivos en el servidor

| Ruta | Qué es |
|---|---|
| `/srv/llaneros/` | Clon del repositorio (dueño: `deploy`) |
| `/srv/llaneros/.env` | Secretos de producción (permisos 600). **Solo existe en el servidor** |
| `/etc/nginx/sites-available/llaneros.chas.rocks` | Sitio de Nginx (plantilla: `deploy/nginx/llaneros.chas.rocks.conf`) |
| `/etc/nginx/sites-available/00-default` | Sitio por defecto que rechaza dominios desconocidos (`deploy/nginx/00-default.conf`) |
| `/etc/letsencrypt/live/llaneros.chas.rocks/` | Certificado |
| `/usr/local/sbin/llaneros-backup` | Script de respaldo (copia de `deploy/backup.sh`) |
| `/etc/cron.d/llaneros-backup` | Respaldo diario a las 09:00 UTC (03:00 CDMX) |
| `/srv/backups/llaneros/` | Respaldos (`.dump`, últimos 7 días) |
| `/var/log/llaneros-backup.log` | Log de los respaldos |

## Actualizar el sitio

Después de hacer push a `main` en GitHub:

```bash
ssh deploy@31.97.7.80
cd /srv/llaneros && ./deploy.sh
```

`deploy.sh` corre, en orden: `git pull` → build → levantar la base → migraciones → `up -d` →
verificación de `/health/`. Si la verificación falla, muestra los últimos logs y termina con error.

## Comandos útiles

Todos desde `/srv/llaneros`:

```bash
docker compose ps                         # estado y salud de los contenedores
docker compose logs -f web                # peticiones y errores de Django/gunicorn
docker compose logs -f cron               # corridas de sync_codeforces
docker compose logs --tail=100 db

docker compose exec web python manage.py createsuperuser
docker compose exec web python manage.py sync_codeforces -v2              # sincronizar a mano
docker compose exec web python manage.py sync_codeforces --completo -v2
docker compose exec web python manage.py shell

docker compose restart web                # tras cambiar .env: mejor `docker compose up -d`
curl -s http://127.0.0.1:8001/health/     # {"status": "ok"}
```

Para revisar Nginx y certbot:

```bash
sudo nginx -t && sudo systemctl reload nginx
sudo tail -f /var/log/nginx/access.log /var/log/nginx/error.log
sudo certbot certificates
sudo certbot renew --dry-run
```

**Cambiar variables de entorno:** edita `/srv/llaneros/.env` y corre `docker compose up -d`. Así se
recrean los contenedores con los valores nuevos; `restart` no vuelve a leer el `.env`.

## Respaldos

Corren todos los días a las 09:00 UTC y se guardan en `/srv/backups/llaneros/` en formato
`pg_dump --format=custom`. Se conservan los últimos 7 días.

```bash
sudo /usr/local/sbin/llaneros-backup        # respaldo manual
ls -lh /srv/backups/llaneros/
```

### Restaurar un respaldo

Esto **reemplaza** los datos actuales. Antes, saca un respaldo manual por si acaso.

```bash
cd /srv/llaneros
sudo /usr/local/sbin/llaneros-backup                       # respaldo del estado actual
docker compose stop web cron                               # que nadie escriba mientras tanto
docker exec -i llaneros-db pg_restore -U llaneros -d llaneros --clean --if-exists --no-owner \
  < /srv/backups/llaneros/llaneros-AAAAMMDD-HHMMSS.dump
docker compose up -d
curl -s http://127.0.0.1:8001/health/
```

Para llevarte un respaldo a tu computadora:
`scp deploy@31.97.7.80:/srv/backups/llaneros/llaneros-*.dump .` (los archivos son de root con
permisos 600; si `deploy` no los puede leer, cópialos como root).

## Agregar otro proyecto al mismo VPS

Ejemplo: un proyecto nuevo en `otro.chas.rocks`.

1. **DNS:** en GoDaddy, en *Mis productos → chas.rocks → DNS → Agregar registro nuevo*, crea un
   registro `A` con nombre `otro`, valor `31.97.7.80` y TTL de 1 hora. Verifica la propagación con
   `dig +short otro.chas.rocks`, que debe responder `31.97.7.80`.
2. **Puerto:** toma el siguiente libre de la tabla de arriba (8002) y anótalo ahí.
3. **Proyecto:** clónalo en su propio directorio, por ejemplo `/srv/otro`. En su compose:
   - `name: otro`, y nombres de contenedores, redes y volúmenes con prefijo `otro-`.
   - Publica el puerto **solo** en localhost: `"127.0.0.1:8002:<puerto interno>"`.
   - Sin `ports` para su base de datos.
4. **Nginx:** copia `deploy/nginx/llaneros.chas.rocks.conf` como
   `/etc/nginx/sites-available/otro.chas.rocks`. Cambia `server_name` y el puerto de `proxy_pass`, y
   actívalo:
   ```bash
   sudo ln -s /etc/nginx/sites-available/otro.chas.rocks /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```
5. **Certificado:** `sudo certbot --nginx -d otro.chas.rocks --redirect`. La renovación ya queda
   cubierta por el mismo timer.
6. No hace falta tocar `ufw`: el 80 y el 443 ya están abiertos y los puertos internos no se exponen.

Para el dominio principal `chas.rocks` el procedimiento es el mismo, con
`server_name chas.rocks www.chas.rocks;` y `certbot --nginx -d chas.rocks -d www.chas.rocks`.

## Primer despliegue (referencia)

Así se hizo la instalación inicial, como `root`:

```bash
apt-get install -y nginx certbot python3-certbot-nginx
adduser --disabled-password --gecos "" deploy && usermod -aG docker deploy
install -d -o deploy -g deploy /srv/llaneros
sudo -u deploy git clone https://github.com/Dust-Man/cuartel_defensor.git /srv/llaneros
# .env con secretos generados en el servidor (ver .env.example), chmod 600
sudo -u deploy /srv/llaneros/deploy.sh
docker compose exec web python manage.py seed_llaneros     # datos base, sin --demo (luego handles reales)
cp deploy/nginx/*.conf → sites-available, symlinks (se quitó sites-enabled/default), nginx -t, reload
certbot --nginx -d llaneros.chas.rocks --redirect -m <correo> --agree-tos
# HSTS se activó en .env después de tener el certificado (antes estaba en 0)
install -m 755 deploy/backup.sh /usr/local/sbin/llaneros-backup
install -m 644 deploy/cron.d/llaneros-backup /etc/cron.d/llaneros-backup
ufw allow OpenSSH && ufw allow 80/tcp && ufw allow 443/tcp && ufw --force enable
fallocate -l 2G /swapfile …   # swap de 2 GB en /etc/fstab, vm.swappiness=10
```

## Seguridad: pendiente de decidir

Hoy SSH permite entrar como `root` **con contraseña**: `/etc/ssh/sshd_config.d/50-cloud-init.conf`
tiene `PasswordAuthentication yes` y le gana a `60-cloudimg-settings.conf`. Se recomienda, después de
confirmar que entras con llave como `deploy`:

1. Cambiar `PasswordAuthentication yes` por `no` en `50-cloud-init.conf`.
2. Probar la configuración con `sudo sshd -t` y aplicarla con `sudo systemctl reload ssh`.
3. **Sin cerrar la sesión actual**, abrir otra terminal y comprobar que todavía entras.

Instalar `fail2ban` también ayuda contra intentos de fuerza bruta.
