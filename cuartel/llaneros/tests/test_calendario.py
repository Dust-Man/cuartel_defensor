"""Calendario feliz: un día tiene carita si ese día se resolvió al menos el ritmo diario."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from llaneros.estadisticas import calendario_feliz, racha_feliz
from llaneros.models import Configuracion, Integrante, ProblemaExterno, ProblemaResuelto

from .utilidades import cdmx

pytestmark = pytest.mark.django_db

HOY = date(2026, 12, 8)  # martes


@pytest.fixture
def config():
    config = Configuracion.obtener()
    config.ritmo_cf = Decimal("2")
    config.save()
    return config


@pytest.fixture
def diego():
    return Integrante.objects.create(nombre="Diego", handle_cf="d")


def resolver(integrante, clave, momento):
    ProblemaResuelto.objects.create(integrante=integrante, clave=clave, primer_ac=momento)


def dias(cal):
    return {d.fecha: d for semana in cal.semanas for d in semana if d}


def test_semanas_de_lunes_a_domingo_solo_con_dias_del_mes(diego, config):
    cal = calendario_feliz(diego, config, HOY)
    # Diciembre 2026 empieza en martes y termina en jueves.
    assert cal.semanas[0][0] is None
    assert cal.semanas[0][1].fecha == date(2026, 12, 1)
    assert cal.semanas[-1][3].fecha == date(2026, 12, 31)
    assert cal.semanas[-1][4] is None
    assert len(dias(cal)) == 31
    assert all(len(semana) == 7 for semana in cal.semanas)


def test_dia_feliz_al_llegar_al_ritmo_sumando_otros_jueces(diego, config):
    resolver(diego, "1A", cdmx(2026, 12, 5, 11))
    resolver(diego, "1B", cdmx(2026, 12, 5, 12))  # 2 de CF: feliz
    resolver(diego, "2A", cdmx(2026, 12, 6, 10))  # 1 de CF…
    ProblemaExterno.objects.create(integrante=diego, url="https://cses.fi/problemset/task/1068",
                                   fecha=date(2026, 12, 6))  # …+ 1 externo: feliz
    resolver(diego, "3A", cdmx(2026, 12, 7, 10))  # solo 1: no
    resolver(diego, "4A", cdmx(2026, 11, 30, 10))  # otro mes: no aparece
    resolver(diego, "4B", cdmx(2026, 11, 30, 11))

    cal = calendario_feliz(diego, config, HOY)
    d = dias(cal)
    assert d[date(2026, 12, 5)].feliz and d[date(2026, 12, 5)].resueltos == 2
    assert d[date(2026, 12, 6)].feliz
    assert not d[date(2026, 12, 7)].feliz and d[date(2026, 12, 7)].resueltos == 1
    assert cal.felices == 2


def test_el_dia_se_corta_en_hora_cdmx(diego, config):
    # 23:30 del día 4 en CDMX ya es día 5 en UTC: cuenta para el 4.
    resolver(diego, "1A", cdmx(2026, 12, 4, 23, 30))
    resolver(diego, "1B", cdmx(2026, 12, 4, 23, 45))
    d = dias(calendario_feliz(diego, config, HOY))
    assert d[date(2026, 12, 4)].feliz
    assert not d[date(2026, 12, 5)].feliz


def test_hoy_y_dias_futuros(diego, config):
    resolver(diego, "1A", cdmx(2026, 12, 8, 9))
    resolver(diego, "1B", cdmx(2026, 12, 8, 10))
    d = dias(calendario_feliz(diego, config, HOY))
    assert d[HOY].es_hoy and d[HOY].feliz
    assert d[date(2026, 12, 9)].futuro and not d[date(2026, 12, 9)].feliz


def test_ritmo_en_cero_no_da_caritas(diego, config):
    config.ritmo_cf = Decimal("0")
    config.save()
    cal = calendario_feliz(diego, config, HOY)
    assert cal.felices == 0


def test_ritmo_con_decimales(diego, config):
    config.ritmo_cf = Decimal("1.5")
    config.save()
    resolver(diego, "1A", cdmx(2026, 12, 5, 11))
    assert calendario_feliz(diego, config, HOY).felices == 0
    resolver(diego, "1B", cdmx(2026, 12, 5, 12))
    assert calendario_feliz(diego, config, HOY).felices == 1


def resolver_n(integrante, dia, n):
    for i in range(n):
        resolver(integrante, f"{dia.isoformat()}-{i}", cdmx(dia.year, dia.month, dia.day, 10 + i))


def test_racha_cruza_meses_y_se_rompe_con_un_dia_flojo(diego, config):
    for dia in (date(2026, 11, 27), date(2026, 11, 29), date(2026, 11, 30), date(2026, 12, 1), date(2026, 12, 2)):
        resolver_n(diego, dia, 2)
    resolver_n(diego, date(2026, 11, 28), 1)  # el 28 no llegó: corta la racha
    assert calendario_feliz(diego, config, date(2026, 12, 2)).racha == 4


def test_hoy_sin_terminar_no_rompe_la_racha(diego, config):
    resolver_n(diego, date(2026, 12, 6), 2)
    resolver_n(diego, date(2026, 12, 7), 2)
    resolver(diego, "hoy", cdmx(2026, 12, 8, 9))  # hoy va 1 de 2
    assert calendario_feliz(diego, config, HOY).racha == 2
    resolver(diego, "hoy2", cdmx(2026, 12, 8, 10))  # ya llegó
    assert calendario_feliz(diego, config, HOY).racha == 3


def test_racha_en_cero_si_ayer_no_llego(diego, config):
    resolver_n(diego, date(2026, 12, 6), 2)
    assert calendario_feliz(diego, config, HOY).racha == 0


def test_racha_mas_larga_que_un_bloque(diego, config):
    for i in range(10):
        resolver_n(diego, HOY - timedelta(days=i), 2)
    assert racha_feliz(diego, 2.0, HOY, bloque=3) == 10


def test_el_panel_muestra_el_calendario_con_caritas(client, diego, config):
    from llaneros.fechas import hoy_cdmx, inicio_del_dia

    hoy = hoy_cdmx()
    resolver(diego, "1A", inicio_del_dia(hoy))
    resolver(diego, "1B", inicio_del_dia(hoy))
    html = client.get("/").content.decode()
    assert "Calendario Feliz" in html
    assert "Día feliz de Diego" in html
    assert "racha: 1 día" in html

    parcial = client.get("/parciales/integrantes/").content.decode()
    assert "Día feliz de Diego" in parcial
