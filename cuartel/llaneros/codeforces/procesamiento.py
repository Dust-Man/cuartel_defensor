"""Funciones puras sobre las respuestas de la API (sin base de datos ni red)."""

from dataclasses import dataclass
from datetime import datetime

from llaneros.fechas import desde_unix


@dataclass(frozen=True)
class PrimerAC:
    clave: str
    nombre: str
    rating: int | None
    momento: datetime
    envio_id: int


def clave_problema(problema: dict) -> str | None:
    """'1850A' para problemas de contest; 'acmsguru/101' para problemsets sin contestId."""
    indice = problema.get("index")
    if not indice:
        return None
    if problema.get("contestId") is not None:
        return f"{problema['contestId']}{indice}"
    if problema.get("problemsetName"):
        return f"{problema['problemsetName']}/{indice}"
    return None


def primeros_ac(envios: list[dict]) -> dict[str, PrimerAC]:
    """Para cada problema único con veredicto OK, el envío aceptado más antiguo.

    No importa el orden en que vengan los envíos ni cuántos AC tenga un problema:
    cuenta una sola vez, en el momento de su primer AC.
    """
    resultado: dict[str, PrimerAC] = {}
    for envio in envios:
        if envio.get("verdict") != "OK":
            continue
        problema = envio.get("problem") or {}
        clave = clave_problema(problema)
        if clave is None:
            continue
        momento = desde_unix(envio["creationTimeSeconds"])
        actual = resultado.get(clave)
        if actual is None or momento < actual.momento:
            resultado[clave] = PrimerAC(
                clave=clave,
                nombre=problema.get("name", ""),
                rating=problema.get("rating"),
                momento=momento,
                envio_id=envio.get("id", 0),
            )
    return resultado


def resueltos_en_contest(envios: list[dict]) -> int:
    """Problemas distintos con AC *durante* el contest (participante oficial).

    Los envíos de práctica o de virtual posteriores no cuentan. El veredicto que
    da la API ya es el final (después de system tests y hacks).
    """
    return len({
        e.get("problem", {}).get("index")
        for e in envios
        if e.get("verdict") == "OK" and e.get("author", {}).get("participantType") == "CONTESTANT"
    })


def contests_futuros(contests: list[dict]) -> list[dict]:
    return sorted(
        (c for c in contests if c.get("phase") == "BEFORE" and c.get("startTimeSeconds")),
        key=lambda c: c["startTimeSeconds"],
    )
