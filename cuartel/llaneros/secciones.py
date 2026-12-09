"""Contexto de cada sección del panel público.

Cada función devuelve el contexto de un partial; la página completa los junta.
Así el render inicial y los refrescos de HTMX usan exactamente lo mismo.
"""

from datetime import timedelta

from . import estadisticas
from .fechas import ahora, hoy_cdmx
from .models import Configuracion, ContestCF, ContestManual, Integrante, ProblemaExterno, Reunion, TemaSemana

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


def recomendados() -> list[ProblemaExterno]:
    """Los problemas de otros jueces más recientes que algún integrante activo recomendó."""
    return list(
        ProblemaExterno.objects.filter(recomendado=True, integrante__activo=True)
        .select_related("integrante")
        .order_by("-fecha", "-creado")[:RECOMENDADOS_A_MOSTRAR]
    )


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
