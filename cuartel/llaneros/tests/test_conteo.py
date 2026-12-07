"""Conteo de resueltos: días, semanas y meses en la zona horaria de CDMX."""

from datetime import date, timedelta

import pytest

from llaneros.estadisticas import contar_resueltos, tarjeta
from llaneros.fechas import fecha_cdmx, lunes_de, primero_del_mes
from llaneros.models import Configuracion, Integrante, ProblemaResuelto

from .utilidades import cdmx

pytestmark = pytest.mark.django_db


@pytest.fixture
def carlos():
    return Integrante.objects.create(nombre="Carlos", handle_cf="carlos")


def resuelto(integrante, clave, momento):
    return ProblemaResuelto.objects.create(integrante=integrante, clave=clave, primer_ac=momento)


def test_el_dia_se_calcula_en_hora_cdmx_y_no_en_utc(carlos):
    # Domingo 29 nov 23:30 en CDMX = lunes 30 nov 05:30 UTC: cuenta el domingo.
    resuelto(carlos, "1A", cdmx(2026, 11, 29, 23, 30))
    # Lunes 30 nov 00:30 en CDMX.
    resuelto(carlos, "1B", cdmx(2026, 11, 30, 0, 30))

    lunes = date(2026, 11, 30)
    assert contar_resueltos(carlos, lunes, lunes) == 1
    assert contar_resueltos(carlos, date(2026, 11, 29), date(2026, 11, 29)) == 1


def test_fecha_cdmx_de_un_instante_utc():
    from datetime import UTC, datetime

    # 05:30 UTC del 30 de noviembre todavía es 29 de noviembre en CDMX (UTC-6).
    assert fecha_cdmx(datetime(2026, 11, 30, 5, 30, tzinfo=UTC)) == date(2026, 11, 29)
    assert fecha_cdmx(datetime(2026, 11, 30, 6, 30, tzinfo=UTC)) == date(2026, 11, 30)


def test_la_semana_empieza_en_lunes():
    assert lunes_de(date(2026, 11, 29)) == date(2026, 11, 23)  # domingo -> lunes anterior
    assert lunes_de(date(2026, 11, 30)) == date(2026, 11, 30)  # lunes
    assert lunes_de(date(2026, 12, 6)) == date(2026, 11, 30)  # domingo siguiente


def test_semana_y_mes_cruzando_fin_de_mes(carlos):
    resuelto(carlos, "1A", cdmx(2026, 11, 29, 23, 30))  # domingo: semana anterior
    resuelto(carlos, "1B", cdmx(2026, 11, 30, 0, 30))  # lunes 30 nov
    resuelto(carlos, "1C", cdmx(2026, 12, 1, 0, 10))  # martes 1 dic

    hoy = date(2026, 12, 1)
    config = Configuracion.obtener()
    t = tarjeta(carlos, config, hoy)
    assert t.hoy == 1
    assert t.semana == 2  # lunes 30 nov + martes 1 dic
    assert t.mes == 1  # solo diciembre
    assert primero_del_mes(hoy) == date(2026, 12, 1)


def test_promedio_diario_usa_los_ultimos_30_dias(carlos):
    hoy = date(2026, 11, 30)
    for i in range(30):  # uno por día, de hoy a hace 29 días
        dia = hoy - timedelta(days=i)
        resuelto(carlos, f"P{i}", cdmx(dia.year, dia.month, dia.day, 12, 0))
    resuelto(carlos, "VIEJO", cdmx(2026, 10, 31, 12, 0))  # hace 30 días: fuera de la ventana

    t = tarjeta(carlos, Configuracion.obtener(), hoy)
    assert t.promedio == 1.0


def test_indicador_de_ritmo_y_meta_del_dia(carlos):
    config = Configuracion.obtener()
    config.ritmo_cf = 2
    config.save()
    hoy = date(2026, 11, 30)
    # 14 problemas en los últimos 7 días = 2 por día -> en ritmo
    for i in range(14):
        dia = hoy - timedelta(days=i % 7)
        resuelto(carlos, f"P{i}", cdmx(dia.year, dia.month, dia.day, 10, i))

    t = tarjeta(carlos, config, hoy)
    assert t.en_ritmo is True
    assert t.hoy == 2 and t.cumple_hoy is True
    assert t.expresion == "feliz"

    config.ritmo_cf = 3
    t = tarjeta(carlos, config, hoy)
    assert t.en_ritmo is False
    assert t.expresion == "seria"
