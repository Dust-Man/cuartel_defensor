"""Rangos de Codeforces y sus colores oficiales."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Rango:
    nombre: str
    desde: int  # rating mínimo
    color: str


# Colores tomados de las clases CSS de codeforces.com (user-gray, user-green, ...).
RANGOS: tuple[Rango, ...] = (
    Rango("Newbie", -10_000, "#808080"),
    Rango("Pupil", 1200, "#008000"),
    Rango("Specialist", 1400, "#03a89e"),
    Rango("Expert", 1600, "#0000ff"),
    Rango("Candidate Master", 1900, "#aa00aa"),
    Rango("Master", 2100, "#ff8c00"),
    Rango("International Master", 2300, "#ff8c00"),
    Rango("Grandmaster", 2400, "#ff0000"),
    Rango("International Grandmaster", 2600, "#ff0000"),
    Rango("Legendary Grandmaster", 3000, "#ff0000"),
)

SIN_RATING = Rango("Sin rating", 0, "#000000")


def rango_de(rating: int | None) -> Rango:
    if rating is None:
        return SIN_RATING
    actual = RANGOS[0]
    for rango in RANGOS:
        if rating >= rango.desde:
            actual = rango
    return actual


def color_rango(rating: int | None) -> str:
    return rango_de(rating).color


def rating_de_rango(nombre: str) -> int | None:
    """Rating mínimo de un rango por nombre (sin distinguir mayúsculas)."""
    for rango in RANGOS:
        if rango.nombre.lower() == nombre.strip().lower():
            return max(rango.desde, 0)
    return None
