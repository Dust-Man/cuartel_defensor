"""Problemas de jueces distintos a Codeforces: enlaces, conteo, autorreporte y panel."""

from datetime import date, timedelta

import pytest
from django.contrib.auth.models import User

from llaneros.estadisticas import contar_resueltos, tarjeta
from llaneros.fechas import hoy_cdmx
from llaneros.jueces import detectar_juez, es_codeforces, etiqueta_problema, lo_cuenta_el_sync, normalizar_url
from llaneros.models import Configuracion, Integrante, ProblemaExterno, ProblemaResuelto
from llaneros.secciones import recomendados

from .utilidades import cdmx

HTMX = {"HTTP_HX_REQUEST": "true"}


# --- Enlaces --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "esperada"),
    [
        ("  https://www.CSES.fi/problemset/task/1068/  ", "https://cses.fi/problemset/task/1068"),
        ("https://atcoder.jp/contests/abc300/tasks/abc300_c#solucion", "https://atcoder.jp/contests/abc300/tasks/abc300_c"),
        ("https://onlinejudge.org/index.php?option=com_onlinejudge&problem=36",
         "https://onlinejudge.org/index.php?option=com_onlinejudge&problem=36"),
    ],
)
def test_normalizar_url(url, esperada):
    assert normalizar_url(url) == esperada


@pytest.mark.parametrize(
    ("url", "juez", "etiqueta"),
    [
        ("https://atcoder.jp/contests/abc300/tasks/abc300_c", "AtCoder", "abc300_c"),
        ("https://cses.fi/problemset/task/1068", "CSES", "task/1068"),
        ("https://open.kattis.com/problems/hello", "Kattis", "hello"),
        ("https://onlinejudge.org/index.php?option=com_onlinejudge&problem=36", "UVa", "problem 36"),
        ("https://vjudge.net/problem/UVA-100", "vJudge", "UVA-100"),
        ("https://juez.desconocido.mx/p/7", "juez.desconocido.mx", "p/7"),
        ("https://codeforces.com/edu/course/2/lesson/4/1/practice/contest/273169/problem/A",
         "Codeforces EDU", "273169A"),
        ("https://codeforces.com/problemset/problem/1850/A", "Codeforces", "1850A"),
        ("https://codeforces.com/contest/1850/problem/B", "Codeforces", "1850B"),
    ],
)
def test_juez_y_etiqueta(url, juez, etiqueta):
    assert detectar_juez(url) == juez
    assert etiqueta_problema(url) == etiqueta


def test_detecta_codeforces():
    assert es_codeforces("https://codeforces.com/problemset/problem/1850/A")
    assert es_codeforces("https://www.codeforces.com/gym/100001/problem/A")
    assert es_codeforces("https://mirror.codeforces.com/contest/1/problem/A")
    assert not es_codeforces("https://atcoder.jp/contests/abc300/tasks/abc300_c")
    assert not es_codeforces("https://notcodeforces.com/x")


def test_edu_no_lo_cuenta_el_sync():
    assert lo_cuenta_el_sync("https://codeforces.com/problemset/problem/1850/A")
    assert lo_cuenta_el_sync("https://codeforces.com/gym/100001/problem/A")
    assert not lo_cuenta_el_sync("https://codeforces.com/edu/course/2/lesson/4/1/practice/contest/273169/problem/A")
    assert not lo_cuenta_el_sync("https://cses.fi/problemset/task/1068")


def test_acepta_codeforces_edu(client, diego):
    reportar(client, diego, "https://codeforces.com/edu/course/2/lesson/4/1/practice/contest/273169/problem/A")
    externo = ProblemaExterno.objects.get()
    assert (externo.juez, externo.etiqueta) == ("Codeforces EDU", "273169A")


# --- Conteo ----------------------------------------------------------------------------


@pytest.mark.django_db
def test_los_externos_suman_a_los_resueltos_del_dia():
    carlos = Integrante.objects.create(nombre="Carlos", handle_cf="c")
    lunes = date(2026, 11, 30)
    ProblemaResuelto.objects.create(integrante=carlos, clave="1A", primer_ac=cdmx(2026, 11, 30, 10))
    ProblemaExterno.objects.create(integrante=carlos, url="https://cses.fi/problemset/task/1068", fecha=lunes)
    ProblemaExterno.objects.create(integrante=carlos, url="https://cses.fi/problemset/task/1083",
                                   fecha=lunes - timedelta(days=1))  # domingo: semana anterior

    assert contar_resueltos(carlos, lunes, lunes) == 2
    t = tarjeta(carlos, Configuracion.obtener(), lunes)
    assert (t.hoy, t.semana, t.mes, t.externos_mes) == (2, 2, 3, 2)


@pytest.mark.django_db
def test_guardar_normaliza_y_detecta_el_juez():
    carlos = Integrante.objects.create(nombre="Carlos")
    p = ProblemaExterno.objects.create(integrante=carlos, url="https://www.atcoder.jp/contests/abc1/tasks/abc1_a/",
                                       fecha=date(2026, 12, 1))
    assert p.url == "https://atcoder.jp/contests/abc1/tasks/abc1_a"
    assert p.juez == "AtCoder"


# --- Autorreporte ------------------------------------------------------------------------




@pytest.fixture
def diego(db):
    return Integrante.objects.create(nombre="Diego", handle_cf="diego")


def url_de(integrante):
    return f"/reportar/{integrante.token_reporte}/jueces/"


def reportar(client, integrante, url, fecha=None, recomendado="si"):
    datos = {"url": url, "fecha": (fecha or hoy_cdmx()).isoformat(), "recomendado": recomendado}
    return client.post(url_de(integrante), datos, **HTMX)


def test_pagina_de_reporte(client, diego):
    html = client.get(url_de(diego)).content.decode()
    assert "¡Hola, Diego!" in html
    assert "¿Lo recomiendas al equipo?" in html
    assert f"/reportar/{diego.token_reporte}/" in html  # enlace a Alcumus


def test_reportar_un_problema(client, diego):
    html = reportar(client, diego, "https://atcoder.jp/contests/abc300/tasks/abc300_c").content.decode()
    assert "¡Guardado! AtCoder · abc300_c" in html
    p = ProblemaExterno.objects.get()
    assert (p.integrante, p.fecha, p.recomendado, p.origen) == (diego, hoy_cdmx(), True, "auto")


def test_no_se_cuenta_dos_veces_el_mismo_problema(client, diego):
    reportar(client, diego, "https://cses.fi/problemset/task/1068")
    html = reportar(client, diego, "https://www.cses.fi/problemset/task/1068/", recomendado="no").content.decode()
    assert "Ya habías registrado este problema" in html
    assert ProblemaExterno.objects.count() == 1


def test_otro_integrante_si_puede_reportar_el_mismo(client, diego):
    carlos = Integrante.objects.create(nombre="Carlos")
    reportar(client, diego, "https://cses.fi/problemset/task/1068")
    reportar(client, carlos, "https://cses.fi/problemset/task/1068")
    assert ProblemaExterno.objects.count() == 2


def test_rechaza_codeforces_fechas_viejas_y_respuestas_incompletas(client, diego):
    html = reportar(client, diego, "https://codeforces.com/problemset/problem/1850/A").content.decode()
    assert "se cuentan solos" in html

    html = reportar(client, diego, "https://cses.fi/problemset/task/1", fecha=hoy_cdmx() - timedelta(days=10)).content.decode()
    assert "últimos 7" in html

    html = client.post(url_de(diego), {"url": "https://cses.fi/problemset/task/2",
                                       "fecha": hoy_cdmx().isoformat()}, **HTMX).content.decode()
    assert "Este campo es obligatorio" in html  # falta "¿lo recomiendas?"

    assert not ProblemaExterno.objects.exists()


def test_quitar_solo_lo_propio_y_reciente(client, diego):
    carlos = Integrante.objects.create(nombre="Carlos")
    propio = ProblemaExterno.objects.create(integrante=diego, url="https://cses.fi/a", fecha=hoy_cdmx())
    viejo = ProblemaExterno.objects.create(integrante=diego, url="https://cses.fi/b",
                                           fecha=hoy_cdmx() - timedelta(days=20))
    ajeno = ProblemaExterno.objects.create(integrante=carlos, url="https://cses.fi/c", fecha=hoy_cdmx())

    client.post(f"{url_de(diego)}{propio.pk}/quitar/", **HTMX)
    client.post(f"{url_de(diego)}{viejo.pk}/quitar/", **HTMX)
    assert client.post(f"{url_de(diego)}{ajeno.pk}/quitar/", **HTMX).status_code == 404

    assert set(ProblemaExterno.objects.values_list("url", flat=True)) == {"https://cses.fi/b", "https://cses.fi/c"}


def test_token_falso_o_integrante_inactivo(client, diego):
    assert client.get("/reportar/falso/jueces/").status_code == 404
    diego.activo = False
    diego.save()
    assert client.get(url_de(diego)).status_code == 404


# --- Panel público y panel de admin -------------------------------------------------------


def test_recomendados_en_el_panel_publico(client, diego):
    ProblemaExterno.objects.create(integrante=diego, url="https://cses.fi/problemset/task/1068",
                                   fecha=hoy_cdmx(), recomendado=True)
    ProblemaExterno.objects.create(integrante=diego, url="https://cses.fi/problemset/task/1083",
                                   fecha=hoy_cdmx(), recomendado=False)
    assert [p.etiqueta for p in recomendados()] == ["task/1068"]
    html = client.get("/").content.decode()
    assert "Problemas Recomendados" in html
    assert "CSES · task/1068" in html and "task/1083" not in html


def test_sin_recomendados_no_aparece_la_seccion(client, diego):
    assert "Problemas Recomendados" not in client.get("/").content.decode()


def test_panel_admin_agrega_y_valida(client, diego):
    client.force_login(User.objects.create_user("coach", is_staff=True))
    datos = {"nuevo-integrante": diego.pk, "nuevo-url": "https://cses.fi/problemset/task/1068",
             "nuevo-fecha": "2026-12-01", "nuevo-recomendado": "on"}
    client.post("/panel/lista/externos/nuevo/", datos, **HTMX)
    p = ProblemaExterno.objects.get()
    assert (p.origen, p.recomendado, p.juez) == ("admin", True, "CSES")

    html = client.post("/panel/lista/externos/nuevo/", datos, **HTMX).content.decode()
    assert "ya registró ese problema" in html
    html = client.post("/panel/lista/externos/nuevo/", {**datos, "nuevo-url": "https://codeforces.com/x"},
                       **HTMX).content.decode()
    assert "se cuentan solos" in html
    assert ProblemaExterno.objects.count() == 1

    html = client.get("/panel/").content.decode()
    assert "Problemas de otros jueces" in html and "Otros jueces" in html and "Enlaces de reporte" in html
