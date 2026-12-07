# Centro de Entrenamiento de los Llaneros de la UAH

Portal de entrenamiento del equipo de ICPC **Llaneros** (Universidad Autónoma de Huertas). Tiene un panel
público que parece dibujado a mano en un pizarrón, con estadísticas de Codeforces y de Alcumus, la
carrera al siguiente rango, el tema de la semana, el próximo contest, la próxima reunión y el desempeño
en el último contest. Incluye un panel de administración propio en `/panel/`.

**Stack:** Django 6.1 + HTMX (sin SPA ni build step) · rough.js para los trazos · SQLite en desarrollo y
PostgreSQL en producción · WhiteNoise · gunicorn · cron.

```
cuartel_defensor/
├── README.md
└── cuartel/                   ← proyecto Django (aquí está manage.py)
    ├── cuartel/               settings, urls, formatos de fecha/número
    ├── llaneros/              la app
    │   ├── codeforces/        cliente de la API, procesamiento y sincronización
    │   ├── alcumus/           fuente de datos de Alcumus (hoy: captura manual)
    │   ├── panel/             panel de administración (/panel/) con HTMX
    │   ├── management/        seed_llaneros, sync_codeforces
    │   ├── templatetags/      muñecos SVG dibujados a mano
    │   ├── static/llaneros/   CSS, dibujo.js, rough.js y htmx (vendorizados)
    │   └── tests/             pruebas (pytest)
    ├── deploy/                ejemplos de cron y systemd
    ├── requirements.txt       dependencias de producción
    ├── requirements-dev.txt   + pytest
    ├── Procfile               para Railway, Render o Heroku
    └── .env.example
```

## Correr localmente

Requiere Python 3.12 o más reciente (se desarrolló con 3.14).

```bash
cd cuartel_defensor
python -m venv .venv
.venv/bin/pip install -r cuartel/requirements-dev.txt

cd cuartel
cp .env.example .env              # deja DEBUG=1 para desarrollo
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py seed_llaneros --demo   # 3 integrantes + datos de demostración
../.venv/bin/python manage.py createsuperuser         # para entrar a /panel/ y /admin/
../.venv/bin/python manage.py runserver
```

- Panel público: http://127.0.0.1:8000/
- Panel de administración: http://127.0.0.1:8000/panel/
- Django admin (respaldo): http://127.0.0.1:8000/admin/

### Datos semilla

`seed_llaneros` crea, sin duplicar si lo corres varias veces:
- La configuración con el objetivo, los ritmos y la meta Pupil = 1200.
- Los integrantes Daniel (`handle_daniel`), Diego (`handle_diego`) y Carlos (`carlosgaelhp`).
- El tema "Binary Search" con 3 recursos y una reunión.

Los handles de Daniel y Diego son de relleno: cámbialos en `/panel/`.

- `--demo` agrega envíos, ratings, Alcumus y contests **inventados**, para ver el panel lleno sin
  depender de la API.
- `--limpiar-demo` los borra. La primera sincronización real también los borra sola.

### Datos reales de Codeforces

```bash
../.venv/bin/python manage.py sync_codeforces -v2          # incremental (solo envíos nuevos)
../.venv/bin/python manage.py sync_codeforces --completo   # descarga todo de nuevo
```

El panel público **nunca** llama a la API: solo lee lo que guardó la última sincronización. El botón
"Forzar actualización" de `/panel/` ejecuta este mismo código en segundo plano.

### Pruebas

```bash
cd cuartel
../.venv/bin/pytest
```

Cubren lo siguiente:
- El conteo de resueltos: días en hora CDMX, semanas que empiezan en lunes y fin de mes.
- Problemas únicos contados en la fecha de su primer AC, también entre sincronizaciones incrementales.
- La posición en la carrera y los colores de rango.
- El cliente HTTP: pausa entre llamadas, reintentos y handle inexistente.
- La sincronización con un cliente falso: API caída, cambio de handle, envíos en evaluación y candado.
- El panel: permisos, edición en línea, temas y Alcumus.
- El autorreporte con token.

## Cómo se calculan los números

| Dato | Definición |
|---|---|
| Resuelto | Problema **único** de Codeforces (`contestId` + `index`) con veredicto `OK`, contado en la fecha de su **primer** AC, **más** los problemas de otros jueces que reportó el integrante (en el día que indicó). |
| Hoy / semana / mes | Días calendario de **CDMX** (`America/Mexico_City`); la semana empieza en **lunes**. |
| Promedio diario | Resueltos en los últimos 30 días (incluido hoy) ÷ 30. |
| Palomita / tache | Promedio de los últimos 7 días comparado con el ritmo acordado (lo mismo para Alcumus). |
| Muñeco | Sonrisa grande si hoy ya cumplió el ritmo; normal si va en ritmo; boca recta si va abajo. |
| Carrera | Posición = rating ÷ rating meta (de 0 a 100 %). Sin rating cuenta como 0; al llegar a la meta o pasarla se queda en la meta y celebra. |
| Último contest | El contest **rated** más reciente en que participó algún integrante activo. El lugar y el cambio de rating salen de `user.rating`; los resueltos son los problemas con AC durante el contest (`contest.status`). |
| Próximo contest | El primer contest de `contest.list` con `phase = BEFORE`, salvo que haya uno fijado a mano, activo y futuro en `/panel/`. |

> Codeforces ya no permite filtrar `contest.standings` por handle en contests normales: solo da la tabla
> completa, que pesa varios MB. Por eso los resueltos se cuentan con `contest.status?contestId=…&handle=…`,
> una llamada por integrante y una sola vez por contest, porque queda guardado.

### Sincronización de Codeforces

Cada corrida hace aproximadamente 1 `user.info`, 1 `user.status` y 1 `user.rating` por integrante,
y 1 `contest.list`. La primera vez después de un contest también hace 1 `contest.status` por
participante. Con 3 integrantes tarda unos 15 s.

- **Límite de la API:** deja al menos 2.1 s entre llamadas.
- **Reintentos:** con backoff ante errores de red, 5xx, 429 y "Call limit exceeded".
- **Si Codeforces está caído:** la corrida se detiene en la primera llamada. El panel sigue mostrando
  los datos guardados, la hora de la última actualización exitosa y un aviso.
- **Handle inexistente:** se marca en la tarjeta ("handle?") y los demás integrantes se sincronizan
  normalmente.
- **Cambio de handle:** se borran los datos del handle anterior y se descargan los del nuevo.
- **Envíos en evaluación (`TESTING`):** no se dan por procesados; su veredicto se toma en la siguiente
  corrida.
- **Corridas simultáneas:** un candado en la base de datos evita que el cron y el botón corran a la
  vez. El candado vence a los 20 minutos por si un proceso muere.

## Alcumus

Alcumus (AoPS) **no tiene API pública** y aquí no se hace scraping con credenciales. Hay dos formas de
capturar los datos:

1. **Panel `/panel/` → Alcumus:** una tabla de integrantes por días. Cada casilla se guarda al salir de
   ella; si la dejas vacía, se borra el registro.
2. **Enlace personal de cada integrante** (`/reportar/<token>/`, se copia desde `/panel/` →
   Integrantes): permite reportar los últimos 7 días sin iniciar sesión. Si un enlace se filtra, el
   botón "Nuevo enlace de reporte" invalida el anterior.

Todo pasa por `llaneros/alcumus/__init__.py` (`fuente()`). Si algún día hay una fuente automática,
basta con implementar otra clase con los métodos `total`, `registrar` y `borrar`.

## Problemas de otros jueces

Para lo que se resuelve fuera de Codeforces (AtCoder, CSES, vJudge, omegaUp, Kattis, LeetCode, UVa…),
cada integrante tiene un segundo enlace personal: `/reportar/<token>/jueces/`. Usa el mismo token que el
de Alcumus, así que "Nuevos enlaces" en `/panel/` invalida los dos.

- **Qué pide:** el enlace al problema, si lo recomienda al equipo (sí o no) y el día en que lo resolvió
  (uno de los últimos 7).
- **Conteo:** suma a *Resueltos hoy, semana, mes*, al promedio diario y a la palomita de ritmo. La
  tarjeta muestra aparte cuántos fueron de otros jueces en el mes.
- **Sin duplicados:** cada enlace cuenta una vez por integrante. Antes de comparar se normaliza
  (sin `www.`, sin `#fragmento` y sin diagonal final). Los enlaces de Codeforces se rechazan, porque esos
  ya se cuentan solos.
- **Juez y nombre corto:** se detectan del enlace (`llaneros/jueces.py`), por ejemplo "AtCoder ·
  abc300_c". Un dominio desconocido se muestra tal cual.
- **Correcciones:** el integrante puede quitar lo que reportó en los últimos 7 días. En `/panel/` →
  *Problemas de otros jueces* se puede revisar, corregir o borrar cualquiera.
- **Recomendados:** los 8 más recientes aparecen en el panel público, en **Problemas Recomendados**.

## Panel de administración (`/panel/`)

Requiere un usuario con `is_staff`; el que crea `createsuperuser` sirve. Desde ahí puedes:

- Cambiar el objetivo, los ritmos de Codeforces y de Alcumus, y el rango meta. Si cambias el nombre a
  "Specialist" y dejas el rating vacío, toma 1400 automáticamente, y el título cambia a "Carrera a
  Specialist".
- Agregar, editar y desactivar integrantes: nombre, handle de CF, usuario de Alcumus, orden y activo.
- Editar el tema de la semana y sus recursos, crear temas para semanas futuras y revisar el historial.
  El historial también es público en `/temas/`.
- Administrar reuniones y fijar contests a mano, por ejemplo de otra plataforma.
- Capturar Alcumus y revisar los problemas de otros jueces que reportaron.
- Forzar la actualización de Codeforces y ver el progreso y el último error.

Todo se guarda con HTMX, sin recargar la página.

## Variables de entorno

Ver `cuartel/.env.example`. Las importantes:

| Variable | Uso |
|---|---|
| `DEBUG` | `1` en desarrollo. En producción, omítela o déjala en `0`. |
| `SECRET_KEY` | Obligatoria en producción: `python -c "import secrets; print(secrets.token_urlsafe(50))"`. |
| `ALLOWED_HOSTS` | Dominios separados por comas, p. ej. `llaneros.up.railway.app`. |
| `CSRF_TRUSTED_ORIGINS` | Orígenes con esquema, p. ej. `https://llaneros.up.railway.app`. |
| `DATABASE_URL` | `postgres://…` en producción. Sin definir se usa SQLite. |
| `SECURE_SSL_REDIRECT` | `1` por defecto en producción; `0` si tu proxy ya redirige. |
| `SECURE_HSTS_SECONDS` | `0` por defecto. Actívalo solo cuando todo el dominio use HTTPS. |

## Despliegue

En producción (`DEBUG=0`) los estáticos se sirven con WhiteNoise y con hash en el nombre, así que hay
que correr `collectstatic` en el build. El `Procfile` aplica las migraciones en la fase `release` y
arranca gunicorn.

**Importante:** el servicio web y el cron deben compartir la **misma base de datos PostgreSQL**. SQLite
no sirve cuando son contenedores separados.

### Railway

1. Crea un proyecto desde el repositorio y agrega un servicio **PostgreSQL**.
2. En el servicio web:
   - **Root Directory:** `cuartel`
   - **Build Command:** `pip install -r requirements.txt && python manage.py collectstatic --noinput`
   - **Start Command:** el `web` del `Procfile`. Las migraciones las aplica la fase `release` del
     Procfile; si tu configuración no la ejecuta, antepón `python manage.py migrate --noinput &&` al
     Start Command.
   - **Variables:**
     - `DATABASE_URL=${{Postgres.DATABASE_URL}}`
     - `SECRET_KEY`
     - `ALLOWED_HOSTS=<tu-app>.up.railway.app`
     - `CSRF_TRUSTED_ORIGINS=https://<tu-app>.up.railway.app`
3. Agrega un segundo servicio desde el mismo repositorio para el cron:
   - **Root Directory:** `cuartel`
   - **Start Command:** `python manage.py sync_codeforces`
   - **Cron Schedule:** `*/10 * * * *`
   - Las mismas variables que el servicio web.
4. Crea tu usuario: `railway run python manage.py createsuperuser`. Si quieres los datos base, corre
   también `railway run python manage.py seed_llaneros` (sin `--demo`).

### Render

1. Crea una base **PostgreSQL**.
2. Crea un **Web Service**:
   - **Root Directory:** `cuartel`
   - **Build:** `pip install -r requirements.txt && python manage.py collectstatic --noinput && python manage.py migrate --noinput`
   - **Start:** `gunicorn cuartel.wsgi --workers 2 --threads 4 --timeout 60`
   - Las mismas variables que en Railway, con `DATABASE_URL` igual al *Internal Database URL*.
3. Crea un **Cron Job**:
   - **Root Directory:** `cuartel`
   - **Schedule:** `*/10 * * * *`
   - **Command:** `python manage.py sync_codeforces`
   - Las mismas variables.
4. Desde el **Shell** del web service: `python manage.py createsuperuser`.

### VPS (gunicorn + nginx + cron)

```bash
sudo mkdir -p /srv/llaneros && cd /srv/llaneros   # clona aquí el repositorio
python3 -m venv .venv && .venv/bin/pip install -r cuartel/requirements.txt
cd cuartel && cp .env.example .env                # DEBUG=0, SECRET_KEY, ALLOWED_HOSTS, DATABASE_URL…
../.venv/bin/python manage.py migrate
../.venv/bin/python manage.py collectstatic --noinput
../.venv/bin/python manage.py createsuperuser
../.venv/bin/python manage.py seed_llaneros
```

- **gunicorn como servicio:** usa `deploy/llaneros.service`, copiándolo a `/etc/systemd/system/` y
  luego `systemctl enable --now llaneros`.
- **nginx:** como proxy hacia `127.0.0.1:8000`. Debe mandar el encabezado
  `X-Forwarded-Proto $scheme` y tener HTTPS, por ejemplo con certbot.
- **Sincronización:** agrega las líneas de `deploy/crontab.example` con `crontab -e`: cada 10 minutos
  la incremental y una vez al día la completa.

## Notas de diseño

- **Estilo:** fuente *Architects Daughter*, que trae acentos, ñ y ¡; Gaegu no los tiene.
  - Las cajas, los subrayados y las pistas se dibujan con rough.js, con una semilla fija por elemento,
    y se vuelven a dibujar después de cada swap de HTMX y al cambiar el tamaño de la ventana.
  - Si rough.js no carga, un borde CSS irregular toma su lugar.
- **Muñecos:** SVG generado en Python (`templatetags/dibujo.py`) con una semilla derivada del nombre,
  así que siempre sale el mismo muñeco para la misma persona.
- **Actualización automática:** las tarjetas, la carrera, los contests y el estado se refrescan cada
  60 s con partials de HTMX (`{% partialdef %}` nativo de Django 6).
