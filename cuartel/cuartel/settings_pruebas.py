"""Settings para pytest: no dependen de un .env ni de la red."""

import os

os.environ.setdefault("DEBUG", "1")
os.environ.setdefault("SECRET_KEY", "solo-para-pruebas")

from .settings import *  # noqa: E402,F403

ALLOWED_HOSTS = ["testserver", "localhost"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CODEFORCES_PAUSA_SEGUNDOS = 0
CODEFORCES_REINTENTOS = 2
