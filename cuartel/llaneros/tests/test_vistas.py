"""El panel público y sus partials se renderizan; prioridad del contest manual."""

import io
from datetime import timedelta

import pytest
from django.core.management import call_command

from llaneros.fechas import ahora
from llaneros.models import ContestCF, ContestManual
from llaneros.secciones import proximo_contest

pytestmark = pytest.mark.django_db


@pytest.fixture
def datos_demo():
    call_command("seed_llaneros", "--demo", stdout=io.StringIO())


@pytest.mark.parametrize(
    "url",
    ["/", "/temas/", "/parciales/integrantes/", "/parciales/carrera/", "/parciales/contests/",
     "/parciales/estado/"],
)
def test_paginas(client, datos_demo, url):
    respuesta = client.get(url)
    assert respuesta.status_code == 200


def test_panel_muestra_lo_esencial(client, datos_demo):
    html = client.get("/").content.decode()
    for texto in ["Centro de Entrenamiento de los Llaneros de la UAH", "Hora CDMX", "Hora Colombia",
                  "Clasificar al nacional de ICPC 2027", "Carrera a Pupil", "¡Pupil!", "Binary Search",
                  "Próximo Contest", "Próxima Reunión", "Desempeño Último Contest", "carlosgaelhp",
                  "Ritmo Alcumus"]:
        assert texto in html, texto


def test_partial_no_incluye_la_pagina_completa(client, datos_demo):
    html = client.get("/parciales/carrera/").content.decode()
    assert 'id="carrera"' in html
    assert "<html" not in html


def test_panel_vacio_no_truena(client):
    assert client.get("/").status_code == 200


def test_contest_manual_tiene_prioridad():
    ContestCF.objects.create(contest_id=1, nombre="CF Round", inicio=ahora() + timedelta(days=1))
    assert proximo_contest()["nombre"] == "CF Round"

    ContestManual.objects.create(nombre="ICPC Mexico", plataforma="vJudge", inicio=ahora() + timedelta(days=5))
    assert proximo_contest()["nombre"] == "ICPC Mexico"

    ContestManual.objects.update(activo=False)
    assert proximo_contest()["nombre"] == "CF Round"


def test_health(client):
    respuesta = client.get("/health/")
    assert respuesta.status_code == 200
    assert respuesta.json() == {"status": "ok"}
    assert "no-cache" in respuesta["Cache-Control"]
