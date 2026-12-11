"""Contexto de cada sección del panel público.

Cada función devuelve el contexto de un partial; la página completa los junta.
Así el render inicial y los refrescos de HTMX usan exactamente lo mismo.
"""

from dataclasses import dataclass, field
from datetime import date, timedelta

from . import estadisticas
from .fechas import ahora, fecha_cdmx, hoy_cdmx
from .models import (
    Configuracion,
    ContestCF,
    ContestManual,
    Integrante,
    ProblemaExterno,
    Recomendacion,
    Reunion,
    TemaSemana,
)

RECOMENDADOS_A_MOSTRAR = 8

# Una reunión se sigue mostrando un rato después de empezar.
MARGEN_REUNION = timedelta(hours=2)


def seccion_integrantes(config: Configuracion | None = None) -> dict:
    config = config or Configuracion.obtener()
    hoy = hoy_cdmx()
    integrantes = list(Integrante.objects.activos())
    return {
        "config": config,
        "hoy": hoy,
        "tarjetas": [estadisticas.tarjeta(i, config, hoy) for i in integrantes],
        "calendarios": [estadisticas.calendario_feliz(i, config, hoy) for i in integrantes],
        "dias_semana": estadisticas.DIAS_SEMANA,
        "ritmo_cf": estadisticas.formatear_ritmo(config.ritmo_cf),
        "ritmo_alcumus": estadisticas.formatear_ritmo(config.ritmo_alcumus),
    }


def seccion_carrera(config: Configuracion | None = None) -> dict:
    config = config or Configuracion.obtener()
    return {
        "config": config,
        "corredores": estadisticas.corredores(Integrante.objects.activos(), config.meta_rating),
        "marcas": estadisticas.marcas_eje(config.meta_rating),
    }


def proximo_contest() -> dict | None:
    """El contest manual activo más próximo tiene prioridad sobre el de Codeforces."""
    momento = ahora()
    manual = ContestManual.objects.filter(activo=True, inicio__gte=momento).order_by("inicio").first()
    if manual:
        return {
            "nombre": manual.nombre,
            "plataforma": manual.plataforma,
            "inicio": manual.inicio,
            "enlace": manual.enlace,
            "manual": True,
        }
    cf = ContestCF.objects.filter(inicio__gte=momento).order_by("inicio").first()
    if cf:
        return {
            "nombre": cf.nombre,
            "plataforma": "Codeforces",
            "inicio": cf.inicio,
            "enlace": cf.enlace,
            "manual": False,
        }
    return None


def proxima_reunion() -> Reunion | None:
    return (
        Reunion.objects.filter(fecha_hora__gte=ahora() - MARGEN_REUNION).order_by("fecha_hora").first()
    )


def tema_actual() -> TemaSemana | None:
    return (
        TemaSemana.objects.filter(semana_inicio__lte=hoy_cdmx())
        .prefetch_related("recursos")
        .order_by("-semana_inicio")
        .first()
    )


@dataclass
class ProblemaRecomendado:
    url: str
    juez: str
    etiqueta: str
    fecha: date  # la recomendación más reciente
    nombres: list[str] = field(default_factory=list)
    comentarios: list[tuple[str, str]] = field(default_factory=list)  # (nombre, comentario)

    @property
    def quienes(self) -> str:
        """'Diego', 'Diego y Carlos', 'Daniel, Diego y Carlos'."""
        if len(self.nombres) <= 1:
            return "".join(self.nombres)
        return ", ".join(self.nombres[:-1]) + " y " + self.nombres[-1]


def recomendados() -> list[ProblemaRecomendado]:
    """Lo más reciente que recomendaron los integrantes activos.

    Junta las recomendaciones directas (botón "Recomendar un problema") con los
    problemas de otros jueces marcados como recomendados. Si varios recomiendan
    el mismo enlace, sale una sola vez con todos los nombres.
    """
    entradas = [
        (r.creado, fecha_cdmx(r.creado), r.integrante.nombre, r.url, r.juez, r.etiqueta, r.comentario)
        for r in Recomendacion.objects.filter(integrante__activo=True).select_related("integrante")
    ] + [
        (p.creado, p.fecha, p.integrante.nombre, p.url, p.juez, p.etiqueta, "")
        for p in ProblemaExterno.objects.filter(recomendado=True, integrante__activo=True).select_related("integrante")
    ]
    entradas.sort(key=lambda e: (e[1], e[0]), reverse=True)

    por_url: dict[str, ProblemaRecomendado] = {}
    for _, fecha, nombre, url, juez, etiqueta, comentario in entradas:
        problema = por_url.get(url)
        if problema is None:
            if len(por_url) == RECOMENDADOS_A_MOSTRAR:
                continue
            problema = por_url[url] = ProblemaRecomendado(url, juez, etiqueta, fecha)
        if nombre not in problema.nombres:
            problema.nombres.append(nombre)
        if comentario:
            problema.comentarios.append((nombre, comentario))
    return list(por_url.values())


def seccion_contests() -> dict:
    return {
        "proximo": proximo_contest(),
        "reunion": proxima_reunion(),
        "ultimo": estadisticas.ultimo_contest(Integrante.objects.activos()),
    }


def seccion_estado(config: Configuracion | None = None) -> dict:
    return {"config": config or Configuracion.obtener()}


def pagina_completa() -> dict:
    config = Configuracion.obtener()
    contexto = {}
    contexto.update(seccion_integrantes(config))
    contexto.update(seccion_carrera(config))
    contexto.update(seccion_contests())
    contexto.update(
        {
            "config": config,
            "tema": tema_actual(),
            "recomendados": recomendados(),
        }
    )
    return contexto
