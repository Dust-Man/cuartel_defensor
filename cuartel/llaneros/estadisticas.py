"""Cálculos que alimentan el panel: conteos de resueltos, ritmo y carrera.

Definiciones (también se muestran en la interfaz):
- "Hoy", "esta semana" (desde el lunes) y "este mes" usan días de CDMX.
- Un problema cuenta en la fecha de su PRIMER AC (ver `ProblemaResuelto`).
- Los problemas de otros jueces (`ProblemaExterno`) suman en el día que reportó el integrante.
- Promedio diario = resueltos en los últimos 30 días (incluido hoy) / 30.
- "Va en ritmo" = promedio de los últimos 7 días >= ritmo acordado.
- Calendario feliz: un día es feliz si ese día se resolvieron al menos el ritmo
  diario acordado (sin importar promedios de la semana o del mes).
"""

import calendar
from collections import Counter
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from . import alcumus
from .fechas import fecha_cdmx, hoy_cdmx, inicio_del_dia, lunes_de, primero_del_mes
from .models import Configuracion, Integrante, ParticipacionContest
from .rangos import Rango, rango_de

DIAS_PROMEDIO = 30
DIAS_RITMO = 7


def contar_codeforces(integrante: Integrante, desde: date, hasta: date) -> int:
    """Problemas únicos de CF con primer AC entre `desde` y `hasta` (días CDMX, inclusive)."""
    return integrante.resueltos.filter(
        primer_ac__gte=inicio_del_dia(desde),
        primer_ac__lt=inicio_del_dia(hasta + timedelta(days=1)),
    ).count()


def contar_externos(integrante: Integrante, desde: date, hasta: date) -> int:
    """Problemas de otros jueces reportados para días entre `desde` y `hasta` (inclusive)."""
    return integrante.externos.filter(fecha__gte=desde, fecha__lte=hasta).count()


def contar_resueltos(integrante: Integrante, desde: date, hasta: date) -> int:
    """Total de resueltos: Codeforces + otros jueces."""
    return contar_codeforces(integrante, desde, hasta) + contar_externos(integrante, desde, hasta)


@dataclass
class Tarjeta:
    integrante: Integrante
    rango: Rango
    hoy: int
    semana: int
    mes: int
    promedio: float
    promedio_ritmo: float
    externos_mes: int
    alcumus_hoy: int
    alcumus_semana: int
    alcumus_promedio: float
    en_ritmo: bool
    alcumus_en_ritmo: bool
    cumple_hoy: bool

    @property
    def expresion(self) -> str:
        """Expresión del muñeco: 'feliz' si ya cumplió hoy, 'normal' si va en ritmo, 'seria' si no."""
        if self.cumple_hoy:
            return "feliz"
        return "normal" if self.en_ritmo else "seria"


def tarjeta(integrante: Integrante, config: Configuracion, hoy: date | None = None) -> Tarjeta:
    hoy = hoy or hoy_cdmx()
    ritmo_cf = float(config.ritmo_cf)
    ritmo_alc = float(config.ritmo_alcumus)
    fuente = alcumus.fuente()

    resueltos_hoy = contar_resueltos(integrante, hoy, hoy)
    ultimos_30 = contar_resueltos(integrante, hoy - timedelta(days=DIAS_PROMEDIO - 1), hoy)
    ultimos_7 = contar_resueltos(integrante, hoy - timedelta(days=DIAS_RITMO - 1), hoy)
    alc_hoy = fuente.total(integrante, hoy, hoy)
    alc_30 = fuente.total(integrante, hoy - timedelta(days=DIAS_PROMEDIO - 1), hoy)
    alc_7 = fuente.total(integrante, hoy - timedelta(days=DIAS_RITMO - 1), hoy)

    return Tarjeta(
        integrante=integrante,
        rango=rango_de(integrante.rating),
        hoy=resueltos_hoy,
        semana=contar_resueltos(integrante, lunes_de(hoy), hoy),
        mes=contar_resueltos(integrante, primero_del_mes(hoy), hoy),
        promedio=round(ultimos_30 / DIAS_PROMEDIO, 1),
        promedio_ritmo=round(ultimos_7 / DIAS_RITMO, 1),
        externos_mes=contar_externos(integrante, primero_del_mes(hoy), hoy),
        alcumus_hoy=alc_hoy,
        alcumus_semana=fuente.total(integrante, lunes_de(hoy), hoy),
        alcumus_promedio=round(alc_30 / DIAS_PROMEDIO, 1),
        en_ritmo=ultimos_7 / DIAS_RITMO >= ritmo_cf,
        alcumus_en_ritmo=alc_7 / DIAS_RITMO >= ritmo_alc,
        cumple_hoy=ritmo_cf > 0 and resueltos_hoy >= ritmo_cf,
    )


# --- Calendario feliz ---------------------------------------------------------

DIAS_SEMANA = ("Lu", "Ma", "Mi", "Ju", "Vi", "Sá", "Do")


def resueltos_por_dia(integrante: Integrante, desde: date, hasta: date) -> Counter:
    """{fecha CDMX: resueltos} entre `desde` y `hasta` (Codeforces + otros jueces).

    Se agrupa en Python para que el corte del día sea CDMX igual en SQLite y Postgres.
    """
    conteo = Counter(
        fecha_cdmx(momento)
        for momento in integrante.resueltos.filter(
            primer_ac__gte=inicio_del_dia(desde),
            primer_ac__lt=inicio_del_dia(hasta + timedelta(days=1)),
        ).values_list("primer_ac", flat=True)
    )
    conteo.update(
        integrante.externos.filter(fecha__gte=desde, fecha__lte=hasta).values_list("fecha", flat=True)
    )
    return conteo


@dataclass
class DiaCalendario:
    fecha: date
    resueltos: int
    feliz: bool
    es_hoy: bool
    futuro: bool


@dataclass
class CalendarioFeliz:
    integrante: Integrante
    semanas: list[list[DiaCalendario | None]]  # semanas de lunes a domingo; None = otro mes
    felices: int  # días felices del mes
    racha: int  # días felices seguidos hasta hoy


def calendario_feliz(integrante: Integrante, config: Configuracion, hoy: date | None = None) -> CalendarioFeliz:
    """El mes en curso de un integrante, marcando los días en que cumplió el ritmo diario."""
    hoy = hoy or hoy_cdmx()
    ritmo = float(config.ritmo_cf)
    inicio = primero_del_mes(hoy)
    fin = date(hoy.year, hoy.month, calendar.monthrange(hoy.year, hoy.month)[1])
    conteo = resueltos_por_dia(integrante, inicio, min(hoy, fin))

    semanas = []
    for semana in calendar.Calendar(firstweekday=0).monthdatescalendar(hoy.year, hoy.month):
        fila = []
        for dia in semana:
            if dia.month != hoy.month:
                fila.append(None)
                continue
            resueltos = conteo.get(dia, 0)
            fila.append(DiaCalendario(
                fecha=dia,
                resueltos=resueltos,
                feliz=ritmo > 0 and dia <= hoy and resueltos >= ritmo,
                es_hoy=dia == hoy,
                futuro=dia > hoy,
            ))
        semanas.append(fila)
    felices = sum(1 for fila in semanas for d in fila if d and d.feliz)
    return CalendarioFeliz(integrante, semanas, felices, racha_feliz(integrante, ritmo, hoy))


def racha_feliz(integrante: Integrante, ritmo: float, hoy: date, bloque: int = 60) -> int:
    """Días felices seguidos que terminan hoy (cruza meses).

    Si hoy todavía no llega al ritmo, la racha no se rompe: se cuenta hasta ayer.
    Se consulta hacia atrás en bloques de `bloque` días hasta encontrar un día no feliz.
    """
    if ritmo <= 0:
        return 0
    racha = 0
    dia = hoy
    while True:
        desde = dia - timedelta(days=bloque - 1)
        conteo = resueltos_por_dia(integrante, desde, dia)
        while dia >= desde:
            if conteo.get(dia, 0) >= ritmo:
                racha += 1
            elif dia != hoy:
                return racha
            dia -= timedelta(days=1)


# --- Carrera al rango meta ---------------------------------------------------


@dataclass
class Corredor:
    integrante: Integrante
    rating: int | None
    porcentaje: float  # 0–100 sobre la pista
    llego: bool


def posicion_carrera(rating: int | None, meta: int) -> tuple[float, bool]:
    """Posición (0–100 %) en la pista de 0 a `meta`. Sin rating cuenta como 0."""
    if meta <= 0:
        return 100.0, True
    valor = max(rating or 0, 0)
    if valor >= meta:
        return 100.0, True
    return round(valor * 100 / meta, 2), False


def marcas_eje(meta: int, divisiones: int = 4) -> list[dict]:
    return [
        {"valor": round(meta * i / divisiones), "porcentaje": round(100 * i / divisiones, 2)}
        for i in range(divisiones + 1)
    ]


def corredores(integrantes, meta: int) -> list[Corredor]:
    resultado = []
    for integrante in integrantes:
        porcentaje, llego = posicion_carrera(integrante.rating, meta)
        resultado.append(Corredor(integrante, integrante.rating, porcentaje, llego))
    return resultado


# --- Último contest --------------------------------------------------------


@dataclass
class ResultadoUltimoContest:
    contest_id: int
    contest_nombre: str
    fecha: object
    filas: list[tuple[Integrante, ParticipacionContest | None]]


def ultimo_contest(integrantes) -> ResultadoUltimoContest | None:
    """El contest rated más reciente en que participó algún integrante activo."""
    integrantes = list(integrantes)
    ultima = (
        ParticipacionContest.objects.filter(integrante__in=integrantes).order_by("-fecha").first()
    )
    if ultima is None:
        return None
    por_integrante = {
        p.integrante_id: p
        for p in ParticipacionContest.objects.filter(
            contest_id=ultima.contest_id, integrante__in=integrantes
        )
    }
    return ResultadoUltimoContest(
        contest_id=ultima.contest_id,
        contest_nombre=ultima.contest_nombre,
        fecha=ultima.fecha,
        filas=[(i, por_integrante.get(i.pk)) for i in integrantes],
    )


def formatear_ritmo(valor: Decimal) -> str:
    """3.0 -> '3', 2.5 -> '2.5'."""
    return f"{valor.normalize():f}" if isinstance(valor, Decimal) else str(valor)
