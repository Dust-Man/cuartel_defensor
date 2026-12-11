"""Botón "Recomendar un problema": enlace personal, panel público y moderación en /panel/."""

from datetime import timedelta

import pytest
from django.contrib.auth.models import User

from llaneros.estadisticas import contar_resueltos
from llaneros.fechas import hoy_cdmx
from llaneros.models import Integrante, ProblemaExterno, Recomendacion
from llaneros.secciones import RECOMENDADOS_A_MOSTRAR, recomendados

HTMX = {"HTTP_HX_REQUEST": "true"}
CF = "https://codeforces.com/problemset/problem/1850/A"

pytestmark = pytest.mark.django_db


@pytest.fixture
def diego():
    return Integrante.objects.create(nombre="Diego", handle_cf="diego")


@pytest.fixture
def carlos():
    return Integrante.objects.create(nombre="Carlos", handle_cf="carlos")


def url_de(integrante):
    return f"/reportar/{integrante.token_reporte}/recomendar/"


def recomendar(client, integrante, url, comentario=""):
    return client.post(url_de(integrante), {"url": url, "comentario": comentario}, **HTMX)


# --- Enlace personal ------------------------------------------------------------------


def test_el_boton_aparece_en_las_paginas_personales(client, diego):
    for pagina in (f"/reportar/{diego.token_reporte}/", f"/reportar/{diego.token_reporte}/jueces/"):
        html = client.get(pagina).content.decode()
        assert "Recomendar un problema" in html
        assert url_de(diego) in html


def test_pagina_de_recomendar(client, diego):
    respuesta = client.get(url_de(diego))
    html = respuesta.content.decode()
    assert respuesta.status_code == 200
    assert "¡Hola, Diego!" in html
    assert "Todavía no recomiendas nada." in html
    assert "noindex" in html


def test_token_invalido_o_integrante_inactivo_da_404(client, diego):
    assert client.get("/reportar/no-existe/recomendar/").status_code == 404
    diego.activo = False
    diego.save()
    assert client.get(url_de(diego)).status_code == 404


def test_recomendar_un_problema_de_codeforces_no_suma_a_los_resueltos(client, diego):
    html = recomendar(client, diego, f"  {CF}/  ", "Buen ejercicio").content.decode()
    assert "¡Recomendado! Codeforces · 1850A" in html
    assert 'id="recomendar"' in html and "<html" not in html  # solo el partial

    r = Recomendacion.objects.get()
    assert (r.integrante, r.url, r.juez, r.comentario) == (diego, CF, "Codeforces", "Buen ejercicio")
    assert contar_resueltos(diego, hoy_cdmx() - timedelta(days=30), hoy_cdmx()) == 0
    assert not ProblemaExterno.objects.exists()


def test_no_se_recomienda_dos_veces_lo_mismo(client, diego, carlos):
    recomendar(client, diego, CF)
    html = recomendar(client, diego, CF.replace("https://", "https://www.")).content.decode()
    assert "Ya habías recomendado este problema." in html
    recomendar(client, carlos, CF)  # otro integrante sí puede
    assert Recomendacion.objects.count() == 2


def test_enlace_invalido(client, diego):
    html = recomendar(client, diego, "no es un enlace").content.decode()
    assert "campo--error" in html
    assert not Recomendacion.objects.exists()


def test_quitar_solo_las_propias(client, diego, carlos):
    recomendar(client, diego, CF)
    r = Recomendacion.objects.get()
    assert client.post(f"/reportar/{carlos.token_reporte}/recomendar/{r.pk}/quitar/", **HTMX).status_code == 404
    assert client.get(f"/reportar/{diego.token_reporte}/recomendar/{r.pk}/quitar/").status_code == 405

    html = client.post(f"/reportar/{diego.token_reporte}/recomendar/{r.pk}/quitar/", **HTMX).content.decode()
    assert "Quitada." in html
    assert not Recomendacion.objects.exists()


# --- Panel público ----------------------------------------------------------------------


def test_aparece_en_el_panel_publico_con_comentario(client, diego):
    recomendar(client, diego, CF, "Para calentar")
    html = client.get("/").content.decode()
    assert "Problemas Recomendados" in html
    assert "Codeforces · 1850A" in html
    assert "lo recomienda Diego" in html
    assert "Para calentar" in html


def test_varios_recomiendan_lo_mismo_sale_una_vez(diego, carlos):
    Recomendacion.objects.create(integrante=diego, url=CF, comentario="Fácil")
    ProblemaExterno.objects.create(integrante=carlos, url="https://cses.fi/problemset/task/1068",
                                   fecha=hoy_cdmx(), recomendado=True)
    Recomendacion.objects.create(integrante=carlos, url=CF)
    lista = recomendados()
    assert len(lista) == 2
    cf = next(p for p in lista if p.url == CF)
    assert sorted(cf.nombres) == ["Carlos", "Diego"]
    assert cf.quienes in ("Carlos y Diego", "Diego y Carlos")
    assert cf.comentarios == [("Diego", "Fácil")]


def test_los_problemas_externos_recomendados_siguen_apareciendo(diego):
    ProblemaExterno.objects.create(integrante=diego, url="https://cses.fi/problemset/task/1068",
                                   fecha=hoy_cdmx(), recomendado=True)
    ProblemaExterno.objects.create(integrante=diego, url="https://cses.fi/problemset/task/1083",
                                   fecha=hoy_cdmx(), recomendado=False)
    assert [p.etiqueta for p in recomendados()] == ["task/1068"]


def test_inactivos_no_aparecen_y_hay_limite(diego, carlos):
    carlos.activo = False
    carlos.save()
    Recomendacion.objects.create(integrante=carlos, url=CF)
    for i in range(RECOMENDADOS_A_MOSTRAR + 3):
        Recomendacion.objects.create(integrante=diego, url=f"https://atcoder.jp/contests/abc{300 + i}/tasks/abc{300 + i}_a")
    lista = recomendados()
    assert len(lista) == RECOMENDADOS_A_MOSTRAR
    assert all(p.nombres == ["Diego"] for p in lista)


def test_quienes():
    from llaneros.secciones import ProblemaRecomendado

    p = ProblemaRecomendado("u", "j", "e", hoy_cdmx(), ["Daniel", "Diego", "Carlos"])
    assert p.quienes == "Daniel, Diego y Carlos"


# --- Moderación en /panel/ --------------------------------------------------------------


@pytest.fixture
def staff(client):
    client.force_login(User.objects.create_user("coach", password="x", is_staff=True))
    return client


def test_panel_lista_y_borra_recomendaciones(staff, diego):
    r = Recomendacion.objects.create(integrante=diego, url=CF, comentario="Ojo con los bordes")
    html = staff.get("/panel/").content.decode()
    assert 'id="crud-recomendaciones"' in html
    assert "Ojo con los bordes" in html
    assert f"/reportar/{diego.token_reporte}/recomendar/" in html  # enlace en Integrantes

    staff.post(f"/panel/lista/recomendaciones/{r.pk}/borrar/", **HTMX)
    assert not Recomendacion.objects.exists()


def test_panel_agrega_recomendacion(staff, diego):
    staff.post("/panel/lista/recomendaciones/nuevo/", {
        "nuevo-integrante": diego.pk, "nuevo-url": CF + "#x", "nuevo-comentario": "",
    }, **HTMX)
    r = Recomendacion.objects.get()
    assert (r.url, r.juez) == (CF, "Codeforces")
