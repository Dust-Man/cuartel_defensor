# Imagen de producción del Centro de Entrenamiento de los Llaneros.
# Se construye desde docker-compose.yml (contexto: este directorio).
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Usuario sin privilegios para correr la app.
RUN groupadd --system app && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app

# Dependencias primero: esta capa se reutiliza mientras requirements.txt no cambie.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Estáticos con hash para WhiteNoise. Las variables son solo para este paso del build.
RUN DEBUG=0 SECRET_KEY=solo-para-collectstatic python manage.py collectstatic --noinput \
    && chmod +x scripts/*.sh

USER app
EXPOSE 8000

CMD ["gunicorn", "cuartel.wsgi", "--bind", "0.0.0.0:8000", "--workers", "2", "--threads", "4", \
     "--timeout", "60", "--access-logfile", "-"]
