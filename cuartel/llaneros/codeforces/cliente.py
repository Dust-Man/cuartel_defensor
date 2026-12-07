"""Cliente mínimo de la API pública de Codeforces (https://codeforces.com/apiHelp).

- Respeta una pausa mínima entre llamadas (la API pide ~1 petición cada 2 s).
- Reintenta con backoff ante errores de red, 5xx, 429 y "Call limit exceeded".
- Distingue "handle no encontrado" del resto de errores.
"""

import logging
import re
import time
from collections.abc import Callable

import httpx
from django.conf import settings

log = logging.getLogger("llaneros.codeforces")

_HANDLE_NO_ENCONTRADO = re.compile(r"handles?: User with handle (\S+) not found", re.IGNORECASE)


class ErrorCodeforces(Exception):
    """Fallo de la API (después de los reintentos) o respuesta inesperada."""


class HandleNoEncontrado(ErrorCodeforces):
    def __init__(self, handle: str):
        super().__init__(f"Handle no encontrado en Codeforces: {handle}")
        self.handle = handle


class ClienteCodeforces:
    def __init__(
        self,
        base_url: str | None = None,
        pausa: float | None = None,
        timeout: float | None = None,
        reintentos: int | None = None,
        http: httpx.Client | None = None,
        dormir: Callable[[float], None] = time.sleep,
        reloj: Callable[[], float] = time.monotonic,
    ):
        self.base_url = (base_url or settings.CODEFORCES_API_URL).rstrip("/")
        self.pausa = settings.CODEFORCES_PAUSA_SEGUNDOS if pausa is None else pausa
        self.reintentos = settings.CODEFORCES_REINTENTOS if reintentos is None else reintentos
        self.http = http or httpx.Client(
            timeout=settings.CODEFORCES_TIMEOUT_SEGUNDOS if timeout is None else timeout,
            headers={"User-Agent": "llaneros-centro-de-entrenamiento/1.0"},
        )
        self._dormir = dormir
        self._reloj = reloj
        self._ultima_llamada: float | None = None
        self.llamadas = 0

    # --- Infraestructura ----------------------------------------------------

    def _esperar_turno(self):
        if self._ultima_llamada is not None:
            faltante = self.pausa - (self._reloj() - self._ultima_llamada)
            if faltante > 0:
                self._dormir(faltante)
        self._ultima_llamada = self._reloj()

    def llamar(self, metodo: str, **parametros):
        params = {k: v for k, v in parametros.items() if v is not None}
        ultimo_error = "sin intentos"
        for intento in range(self.reintentos + 1):
            if intento:
                espera = self.pausa * (2**intento)
                log.warning("Reintentando %s en %.1fs (%s)", metodo, espera, ultimo_error)
                self._dormir(espera)
            self._esperar_turno()
            self.llamadas += 1
            try:
                respuesta = self.http.get(f"{self.base_url}/{metodo}", params=params)
            except httpx.HTTPError as exc:
                ultimo_error = f"error de red: {exc.__class__.__name__}"
                continue

            if respuesta.status_code == 429 or respuesta.status_code >= 500:
                ultimo_error = f"HTTP {respuesta.status_code}"
                continue
            try:
                datos = respuesta.json()
            except ValueError:
                ultimo_error = f"respuesta no es JSON (HTTP {respuesta.status_code})"
                continue

            if datos.get("status") == "OK":
                return datos["result"]

            comentario = str(datos.get("comment", ""))
            if "call limit exceeded" in comentario.lower():
                ultimo_error = "límite de llamadas excedido"
                continue
            if coincidencia := _HANDLE_NO_ENCONTRADO.search(comentario):
                raise HandleNoEncontrado(coincidencia.group(1))
            raise ErrorCodeforces(f"{metodo}: {comentario or f'HTTP {respuesta.status_code}'}")

        raise ErrorCodeforces(f"{metodo}: falló tras {self.reintentos + 1} intentos ({ultimo_error})")

    # --- Métodos de la API ----------------------------------------------------

    def user_info(self, handles: list[str]) -> list[dict]:
        return self.llamar("user.info", handles=";".join(handles), checkHistoricHandles="false")

    def user_status(self, handle: str, desde: int | None = None, cantidad: int | None = None) -> list[dict]:
        """Envíos del usuario, del más reciente al más antiguo."""
        return self.llamar("user.status", handle=handle, **{"from": desde, "count": cantidad})

    def user_rating(self, handle: str) -> list[dict]:
        return self.llamar("user.rating", handle=handle)

    def contest_list(self) -> list[dict]:
        return self.llamar("contest.list", gym="false")

    def contest_status(self, contest_id: int, handle: str) -> list[dict]:
        """Envíos de un usuario en un contest.

        Nota: para contests normales, Codeforces ya no permite filtrar
        `contest.standings` por handle (solo la tabla completa, de varios MB),
        así que los resueltos de un contest se calculan con este método.
        """
        return self.llamar("contest.status", contestId=contest_id, handle=handle)
