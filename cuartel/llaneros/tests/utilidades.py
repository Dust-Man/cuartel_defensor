"""Ayudantes para las pruebas: fechas en CDMX y un cliente de Codeforces falso."""

from datetime import datetime

from llaneros.codeforces.cliente import ErrorCodeforces, HandleNoEncontrado
from llaneros.fechas import CDMX


def cdmx(*partes) -> datetime:
    """datetime con zona de CDMX: cdmx(2026, 11, 29, 23, 30)."""
    return datetime(*partes, tzinfo=CDMX)


def unix(momento: datetime) -> int:
    return int(momento.timestamp())


def envio(id_, contest_id, indice, momento, veredicto="OK", nombre=None, rating=None, tipo="PRACTICE"):
    return {
        "author": {"participantType": tipo},
        "id": id_,
        "contestId": contest_id,
        "creationTimeSeconds": unix(momento),
        "problem": {
            "contestId": contest_id,
            "index": indice,
            "name": nombre or f"Problema {contest_id}{indice}",
            **({"rating": rating} if rating else {}),
        },
        "verdict": veredicto,
    }


class ClienteFalso:
    """Imita a ClienteCodeforces con datos en memoria."""

    def __init__(self, usuarios=None, envios=None, ratings=None, contests=None, en_contest=None):
        self.usuarios = usuarios or {}  # handle -> dict de user.info
        self.envios = envios or {}  # handle -> lista de envíos
        self.ratings = ratings or {}  # handle -> lista de cambios de rating
        self.contests = contests or []
        self.en_contest = en_contest or {}  # (contest_id, handle) -> envíos
        self.falla_en: set[str] = set()  # métodos que deben fallar
        self.llamadas = 0
        self.registro: list[tuple] = []

    def _llamada(self, metodo, *args):
        self.llamadas += 1
        self.registro.append((metodo, *args))
        if metodo in self.falla_en:
            raise ErrorCodeforces(f"{metodo}: HTTP 503")

    def user_info(self, handles):
        self._llamada("user.info", tuple(handles))
        for h in handles:
            if h.lower() not in {k.lower() for k in self.usuarios}:
                raise HandleNoEncontrado(h)
        por_handle = {k.lower(): v for k, v in self.usuarios.items()}
        return [{"handle": h, **por_handle[h.lower()]} for h in handles]

    def user_status(self, handle, desde=None, cantidad=None):
        self._llamada("user.status", handle, desde, cantidad)
        envios = sorted(self.envios.get(handle, []), key=lambda e: e["id"], reverse=True)
        if desde is not None:
            envios = envios[desde - 1:]
        if cantidad is not None:
            envios = envios[:cantidad]
        return envios

    def user_rating(self, handle):
        self._llamada("user.rating", handle)
        return self.ratings.get(handle, [])

    def contest_list(self):
        self._llamada("contest.list")
        return self.contests

    def contest_status(self, contest_id, handle):
        self._llamada("contest.status", contest_id, handle)
        return self.en_contest.get((contest_id, handle), [])
