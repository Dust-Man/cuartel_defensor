"""Muñecos tipo stick figure en SVG, con trazo irregular pero estable.

La forma se genera con un generador pseudoaleatorio sembrado con el nombre del
integrante: siempre sale el mismo muñeco para la misma persona, y cada quien
tiene una cabeza un poco distinta.
"""

import hashlib
import math
import random

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from llaneros.rangos import color_rango

register = template.Library()

TINTA = "#2b2b2b"
VERDE = "#2f7d1f"


def _rng(*partes) -> random.Random:
    semilla = hashlib.md5(":".join(map(str, partes)).encode()).hexdigest()[:12]
    return random.Random(int(semilla, 16))


def _n(valor: float) -> str:
    return f"{valor:.1f}"


def _curva_suave(puntos: list[tuple[float, float]]) -> str:
    """Path SVG que pasa por todos los puntos (Catmull-Rom convertido a Bézier)."""
    if len(puntos) < 2:
        return ""
    p = [puntos[0], *puntos, puntos[-1]]
    d = [f"M{_n(p[1][0])} {_n(p[1][1])}"]
    for i in range(1, len(p) - 2):
        p0, p1, p2, p3 = p[i - 1], p[i], p[i + 1], p[i + 2]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        d.append(f"C{_n(c1[0])} {_n(c1[1])} {_n(c2[0])} {_n(c2[1])} {_n(p2[0])} {_n(p2[1])}")
    return " ".join(d)


def _trazo(x1, y1, x2, y2, rng: random.Random, curva: float = 1.2) -> str:
    """Línea a mano: ligeramente curva y con extremos imprecisos."""
    mx = (x1 + x2) / 2 + rng.uniform(-curva, curva)
    my = (y1 + y2) / 2 + rng.uniform(-curva, curva)
    return f"M{_n(x1)} {_n(y1)} Q{_n(mx)} {_n(my)} {_n(x2)} {_n(y2)}"


def _cabeza(cx, cy, r, rng: random.Random) -> str:
    """Círculo deforme con un 'chichón', como dibujado de un solo trazo."""
    aspecto = rng.uniform(0.88, 1.12)
    rx, ry = r * aspecto, r / aspecto
    inicio = rng.uniform(0, 2 * math.pi)
    angulo_chichon = rng.uniform(-math.pi * 0.9, -math.pi * 0.1)  # parte de arriba
    fuerza_chichon = rng.uniform(0.05, 0.14)
    pasos = 16
    vuelta = 2 * math.pi + rng.uniform(0.15, 0.35)  # el trazo se pasa un poco
    puntos = []
    for i in range(pasos + 1):
        a = inicio + vuelta * i / pasos
        diferencia = math.atan2(math.sin(a - angulo_chichon), math.cos(a - angulo_chichon))
        bulto = fuerza_chichon * math.exp(-(diferencia**2) / 0.25)
        k = 1 + rng.uniform(-0.035, 0.035) + bulto
        # al final de la vuelta el trazo se separa un poquito hacia dentro/fuera
        k += (i / pasos) ** 6 * rng.uniform(-0.06, 0.06)
        puntos.append((cx + rx * k * math.cos(a), cy + ry * k * math.sin(a)))
    return _curva_suave(puntos)


def _cara(cx, cy, r, expresion: str, rng: random.Random) -> list[str]:
    caminos = []
    separacion = r * rng.uniform(0.26, 0.36)
    alto_ojo = r * rng.uniform(0.26, 0.36)
    y_ojo = cy - r * rng.uniform(0.18, 0.3)
    for lado in (-1, 1):
        x = cx + lado * separacion + rng.uniform(-1, 1)
        inclinacion = rng.uniform(-1.2, 1.2)
        caminos.append(_trazo(x, y_ojo, x + inclinacion, y_ojo + alto_ojo, rng, 0.6))

    y_boca = cy + r * rng.uniform(0.3, 0.4)
    if expresion == "feliz":
        ancho, hondo = r * 0.48, r * 0.42
    elif expresion == "seria":
        ancho, hondo = r * 0.28, r * -0.02
    else:
        ancho, hondo = r * 0.36, r * 0.22
    desfase = rng.uniform(-r * 0.06, r * 0.06)
    x1, x2 = cx - ancho + desfase, cx + ancho + desfase
    y1 = y_boca + rng.uniform(-1.5, 1.5) - (hondo * 0.25 if expresion == "feliz" else 0)
    y2 = y_boca + rng.uniform(-1.5, 1.5) - (hondo * 0.25 if expresion == "feliz" else 0)
    caminos.append(
        f"M{_n(x1)} {_n(y1)} Q{_n(cx + desfase)} {_n(y_boca + hondo)} {_n(x2)} {_n(y2)}"
    )
    return caminos


def _celebracion(cx, cy, r, rng: random.Random) -> list[str]:
    """Rayitas alrededor de la cabeza, como 'brillos' dibujados."""
    caminos = []
    rayos = 9
    for i in range(rayos):
        a = -math.pi / 2 + (i - (rayos - 1) / 2) * 0.42 + rng.uniform(-0.08, 0.08)
        r1 = r * rng.uniform(1.25, 1.35)
        r2 = r * rng.uniform(1.55, 1.75)
        caminos.append(
            _trazo(cx + r1 * math.cos(a), cy + r1 * math.sin(a),
                   cx + r2 * math.cos(a), cy + r2 * math.sin(a), rng, 0.5)
        )
    return caminos


def _svg(view_box: str, caminos: list[str], etiqueta: str, clase: str, color: str = TINTA,
         extras: list[str] | None = None) -> str:
    cuerpo = "".join(f'<path d="{d}"/>' for d in caminos)
    return format_html(
        '<svg class="{}" viewBox="{}" role="img" aria-label="{}" xmlns="http://www.w3.org/2000/svg">'
        '<g fill="none" stroke="{}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
        "{}</g>{}</svg>",
        clase, view_box, etiqueta, color, mark_safe(cuerpo), mark_safe("".join(extras or [])),
    )


@register.simple_tag
def muneco(nombre: str, expresion: str = "normal") -> str:
    """Muñeco completo: cabeza, ojos de rayita, sonrisa y dos líneas de cuerpo."""
    forma = _rng("muneco", nombre)
    gestos = _rng("cara", nombre, expresion)
    cx, cy, r = 60, 48, forma.uniform(27, 31)
    caminos = [_cabeza(cx, cy, r, forma)]
    caminos += _cara(cx, cy, r, expresion, gestos)

    abajo = cy + r * 0.95
    largo = forma.uniform(48, 58)
    apertura = forma.uniform(10, 18)
    for lado in (-1, 1):
        x1 = cx + lado * r * forma.uniform(0.3, 0.45)
        y1 = abajo - forma.uniform(0, 3)
        x2 = x1 + lado * (apertura + forma.uniform(-3, 3))
        caminos.append(_trazo(x1, y1, x2, y1 + largo, forma, 2.0))

    return _svg("0 0 120 150", caminos, f"Muñeco de {nombre}", f"muneco muneco--{expresion}")


@register.simple_tag
def carita(nombre: str, expresion: str = "normal", celebra: bool = False) -> str:
    """Solo la cabeza (para la carrera)."""
    forma = _rng("muneco", nombre)
    gestos = _rng("cara", nombre, expresion)
    cx, cy, r = 50, 50, forma.uniform(27, 31)
    caminos = [_cabeza(cx, cy, r, forma)]
    caminos += _cara(cx, cy, r, expresion, gestos)
    extras = []
    if celebra:  # rayitas verdes alrededor de la cabeza
        rayos = "".join(f'<path d="{d}"/>' for d in _celebracion(cx, cy, r, gestos))
        extras.append(
            f'<g fill="none" stroke="{VERDE}" stroke-width="3" stroke-linecap="round">{rayos}</g>'
        )
    return _svg("0 0 100 100", caminos, f"Carita de {nombre}", "carita", extras=extras)


@register.simple_tag
def carita_dia(nombre: str, fecha) -> str:
    """Carita feliz verde para el calendario: la cabeza del integrante, con gesto que varía por día."""
    forma = _rng("muneco", nombre)
    gestos = _rng("cara", nombre, "feliz", fecha)
    cx, cy, r = 50, 50, forma.uniform(30, 34)
    caminos = [_cabeza(cx, cy, r, forma)]
    caminos += _cara(cx, cy, r, "feliz", gestos)
    # viewBox recortado a la cabeza: en una celda chica, la cara llena el espacio.
    return _svg("12 12 76 76", caminos, f"Día feliz de {nombre}", "carita carita--dia", color=VERDE)


@register.simple_tag
def palomita(ok: bool, semilla: str = "") -> str:
    """Palomita verde o tache rojo dibujados a mano."""
    rng = _rng("marca", semilla, ok)
    if ok:
        caminos = [
            _curva_suave([
                (6 + rng.uniform(-1, 1), 22 + rng.uniform(-1, 1)),
                (15 + rng.uniform(-1, 1), 31 + rng.uniform(-1, 1)),
                (24, 19 + rng.uniform(-1, 1)),
                (35 + rng.uniform(-1, 1), 5 + rng.uniform(-1, 1)),
            ])
        ]
        return _svg("0 0 40 40", caminos, "Va en ritmo", "marca marca--ok", "#2f9e44")
    caminos = [
        _trazo(8 + rng.uniform(-1, 1), 8, 32 + rng.uniform(-1, 1), 32, rng, 1.5),
        _trazo(32 + rng.uniform(-1, 1), 7, 8 + rng.uniform(-1, 1), 33, rng, 1.5),
    ]
    return _svg("0 0 40 40", caminos, "Va abajo del ritmo", "marca marca--no", "#e03131")


@register.filter
def color_de_rating(rating) -> str:
    return color_rango(rating)


@register.filter
def con_signo(valor) -> str:
    if valor is None:
        return ""
    return f"+{valor}" if valor > 0 else str(valor)
