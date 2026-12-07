"""Panel de administración (/panel/) y autorreporte de Alcumus."""

from datetime import date, timedelta
from unittest import mock

import pytest
from django.contrib.auth.models import User

from llaneros.fechas import hoy_cdmx, lunes_de
from llaneros.models import Configuracion, Integrante, Recurso, RegistroAlcumus, Reunion, TemaSemana

pytestmark = pytest.mark.django_db

HTMX = {"HTTP_HX_REQUEST": "true"}


@pytest.fixture
def staff(client):
    usuario = User.objects.create_user("coach", password="x", is_staff=True)
    client.force_login(usuario)
    return client


@pytest.fixture
def carlos():
    return Integrante.objects.create(nombre="Carlos", handle_cf="carlosgaelhp")


# --- Acceso -------------------------------------------------------------------------


def test_anonimo_va_al_login(client):
    respuesta = client.get("/panel/")
    assert respuesta.status_code == 302
    assert respuesta["Location"].startswith("/panel/entrar/")


def test_anonimo_con_htmx_recibe_hx_redirect(client):
    respuesta = client.post("/panel/config/", {}, **HTMX)
    assert respuesta.status_code == 204
    assert respuesta["HX-Redirect"].startswith("/panel/entrar/")


def test_usuario_sin_staff_no_entra_ni_cicla(client):
    client.force_login(User.objects.create_user("alumno", password="x"))
    assert client.get("/panel/").status_code == 403


def test_login_y_pagina_principal(client, carlos):
    User.objects.create_user("coach", password="secreta-123", is_staff=True)
    respuesta = client.post("/panel/entrar/", {"username": "coach", "password": "secreta-123", "next": "/panel/"})
    assert respuesta.status_code == 302
    html = client.get("/panel/").content.decode()
    for texto in ["Panel de administración", "General", "Codeforces", "Integrantes", "Tema de la Semana",
                  "Alcumus", "Reuniones", "Contests fijados a mano", "carlosgaelhp"]:
        assert texto in html, texto


# --- Configuración ------------------------------------------------------------------


def test_guardar_configuracion(staff):
    datos = {"objetivo": "Ir a la final", "ritmo_cf": "2.5", "ritmo_alcumus": "6",
             "meta_nombre": "Specialist", "meta_rating": ""}
    respuesta = staff.post("/panel/config/", datos, **HTMX)
    assert "¡Guardado!" in respuesta.content.decode()
    config = Configuracion.obtener()
    assert config.objetivo == "Ir a la final"
    assert float(config.ritmo_cf) == 2.5
    assert (config.meta_nombre, config.meta_rating) == ("Specialist", 1400)  # rating oficial


def test_rango_inventado_requiere_rating(staff):
    datos = {"objetivo": "x", "ritmo_cf": "3", "ritmo_alcumus": "5", "meta_nombre": "Leyenda", "meta_rating": ""}
    respuesta = staff.post("/panel/config/", datos, **HTMX)
    assert "Indica el rating" in respuesta.content.decode()
    datos["meta_rating"] = "1500"
    staff.post("/panel/config/", datos, **HTMX)
    assert Configuracion.obtener().meta_rating == 1500


# --- Listas en línea ------------------------------------------------------------------


def test_crud_integrantes(staff):
    respuesta = staff.post("/panel/lista/integrantes/nuevo/", {
        "nuevo-nombre": "Daniel", "nuevo-handle_cf": " tourist ", "nuevo-usuario_alcumus": "", "nuevo-orden": "1",
        "nuevo-activo": "on",
    }, **HTMX)
    assert respuesta.status_code == 200
    daniel = Integrante.objects.get(nombre="Daniel")
    assert daniel.handle_cf == "tourist" and daniel.activo

    formulario = staff.get(f"/panel/lista/integrantes/{daniel.pk}/editar/", **HTMX).content.decode()
    assert 'class="editando"' in formulario

    respuesta = staff.post(f"/panel/lista/integrantes/{daniel.pk}/guardar/", {
        f"e{daniel.pk}-nombre": "Daniel", f"e{daniel.pk}-handle_cf": "tourist", f"e{daniel.pk}-orden": "1",
    }, **HTMX)  # sin "activo" -> desmarcado
    daniel.refresh_from_db()
    assert daniel.activo is False
    assert f'id="integrantes-{daniel.pk}"' in respuesta.content.decode()

    staff.post(f"/panel/lista/integrantes/{daniel.pk}/borrar/", **HTMX)
    assert not Integrante.objects.filter(pk=daniel.pk).exists()


def test_error_de_validacion_regresa_el_formulario(staff):
    respuesta = staff.post("/panel/lista/reuniones/nuevo/", {"nuevo-fecha_hora": "", "nuevo-enlace": "no-es-url"}, **HTMX)
    html = respuesta.content.decode()
    assert "<details class=\"agregar\" open>" in html
    assert Reunion.objects.count() == 0


def test_reunion_en_hora_cdmx(staff):
    staff.post("/panel/lista/reuniones/nuevo/", {
        "nuevo-fecha_hora": "2026-12-05T11:00", "nuevo-detalles": "Upsolving", "nuevo-enlace": "https://meet.google.com/abc",
    }, **HTMX)
    reunion = Reunion.objects.get()
    assert reunion.fecha_hora.isoformat() == "2026-12-05T17:00:00+00:00"  # 11:00 CDMX = 17:00 UTC


def test_entidad_inexistente_da_404(staff):
    assert staff.post("/panel/lista/usuarios/nuevo/", {}, **HTMX).status_code == 404


def test_regenerar_token(staff, carlos):
    anterior = carlos.token_reporte
    staff.post(f"/panel/integrantes/{carlos.pk}/nuevo-token/", **HTMX)
    carlos.refresh_from_db()
    assert carlos.token_reporte != anterior


# --- Tema de la semana ----------------------------------------------------------------


def test_crear_tema_normaliza_al_lunes_y_evita_duplicados(staff):
    miercoles = lunes_de(hoy_cdmx()) + timedelta(days=2)
    staff.post("/panel/tema/nuevo/", {"tema_nuevo-nombre": "DP", "tema_nuevo-semana_inicio": miercoles.isoformat()}, **HTMX)
    tema = TemaSemana.objects.get()
    assert tema.semana_inicio == lunes_de(miercoles)

    respuesta = staff.post("/panel/tema/nuevo/", {"tema_nuevo-nombre": "Grafos",
                                                  "tema_nuevo-semana_inicio": miercoles.isoformat()}, **HTMX)
    assert "Ya hay un tema" in respuesta.content.decode()
    assert TemaSemana.objects.count() == 1


def test_recursos_de_un_tema_e_historial(staff):
    anterior = TemaSemana.objects.create(nombre="Two pointers", semana_inicio=lunes_de(hoy_cdmx()) - timedelta(days=7))
    actual = TemaSemana.objects.create(nombre="Binary Search", semana_inicio=lunes_de(hoy_cdmx()))
    staff.post("/panel/lista/recursos/nuevo/", {"padre": actual.pk, "nuevo-titulo": "CP-Algorithms",
                                                "nuevo-url": "https://cp-algorithms.com", "nuevo-orden": "0"}, **HTMX)
    assert Recurso.objects.get().tema == actual

    html = staff.get(f"/panel/tema/?tema={anterior.pk}", **HTMX).content.decode()
    assert "Editando <strong>Two pointers</strong>" in html
    assert "Binary Search" in html  # sigue en el historial


# --- Alcumus ------------------------------------------------------------------------------


def test_celda_de_alcumus_guarda_y_actualiza_el_total(staff, carlos):
    hoy = hoy_cdmx()
    RegistroAlcumus.objects.create(integrante=carlos, fecha=lunes_de(hoy), cantidad=4)
    respuesta = staff.post(f"/panel/alcumus/{carlos.pk}/", {"fecha": hoy.isoformat(), "cantidad": "7"}, **HTMX)
    html = respuesta.content.decode()
    registro = RegistroAlcumus.objects.get(integrante=carlos, fecha=hoy)
    assert registro.cantidad == 7 and registro.origen == "admin"
    total = 7 if hoy == lunes_de(hoy) else 11
    assert f'id="total-alc-{carlos.pk}" class="total" hx-swap-oob="true">{total}<' in html

    staff.post(f"/panel/alcumus/{carlos.pk}/", {"fecha": hoy.isoformat(), "cantidad": ""}, **HTMX)
    assert not RegistroAlcumus.objects.filter(integrante=carlos, fecha=hoy).exists()


def test_celda_de_alcumus_rechaza_negativos(staff, carlos):
    respuesta = staff.post(f"/panel/alcumus/{carlos.pk}/", {"fecha": hoy_cdmx().isoformat(), "cantidad": "-3"}, **HTMX)
    assert "Número inválido" in respuesta.content.decode()
    assert not RegistroAlcumus.objects.exists()


def test_navegar_semanas_de_alcumus(staff, carlos):
    html = staff.get("/panel/alcumus/?semana=2026-11-04", **HTMX).content.decode()
    assert "Semana del 2 de noviembre" in html


# --- Sincronización ---------------------------------------------------------------------


def test_forzar_actualizacion_lanza_la_sincronizacion(staff):
    with mock.patch("llaneros.codeforces.sincronizacion.sincronizar_en_segundo_plano", return_value=True) as lanzar:
        html = staff.post("/panel/sync/forzar/", {"completo": "1"}, **HTMX).content.decode()
    lanzar.assert_called_once_with(completo=True)
    assert "Actualización iniciada" in html
    assert 'hx-trigger="every 2s"' in html  # el estado se consulta mientras corre


# --- Autorreporte -----------------------------------------------------------------------


def test_autorreporte(client, carlos):
    url = f"/reportar/{carlos.token_reporte}/"
    assert "¡Hola, Carlos!" in client.get(url).content.decode()

    hoy = hoy_cdmx()
    html = client.post(url, {"fecha": hoy.isoformat(), "cantidad": "6"}, **HTMX).content.decode()
    assert "¡Guardado!" in html
    registro = RegistroAlcumus.objects.get(integrante=carlos, fecha=hoy)
    assert (registro.cantidad, registro.origen) == (6, "auto")


def test_autorreporte_no_acepta_fechas_viejas_ni_tokens_falsos(client, carlos):
    url = f"/reportar/{carlos.token_reporte}/"
    vieja = hoy_cdmx() - timedelta(days=30)
    html = client.post(url, {"fecha": vieja.isoformat(), "cantidad": "6"}).content.decode()
    assert "últimos 7 días" in html
    assert not RegistroAlcumus.objects.exists()

    assert client.get("/reportar/token-falso/").status_code == 404
    carlos.activo = False
    carlos.save()
    assert client.get(url).status_code == 404


def test_autorreporte_requiere_csrf(carlos):
    from django.test import Client

    cliente = Client(enforce_csrf_checks=True)
    respuesta = cliente.post(f"/reportar/{carlos.token_reporte}/", {"fecha": date.today().isoformat(), "cantidad": "1"})
    assert respuesta.status_code == 403
