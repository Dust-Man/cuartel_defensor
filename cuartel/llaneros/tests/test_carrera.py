"""Posición de cada integrante en la carrera al rango meta."""

import pytest

from llaneros.estadisticas import corredores, marcas_eje, posicion_carrera
from llaneros.models import Integrante
from llaneros.rangos import color_rango, rango_de


@pytest.mark.parametrize(
    ("rating", "meta", "esperado"),
    [
        (None, 1200, (0.0, False)),  # sin rating: en la salida
        (0, 1200, (0.0, False)),
        (-50, 1200, (0.0, False)),
        (300, 1200, (25.0, False)),
        (600, 1200, (50.0, False)),
        (1199, 1200, (99.92, False)),
        (1200, 1200, (100.0, True)),  # llegó
        (1350, 1200, (100.0, True)),  # se pasó: se queda en la meta
        (700, 1400, (50.0, False)),  # meta cambiada a Specialist
    ],
)
def test_posicion_carrera(rating, meta, esperado):
    assert posicion_carrera(rating, meta) == esperado


def test_marcas_del_eje():
    assert [m["valor"] for m in marcas_eje(1200)] == [0, 300, 600, 900, 1200]
    assert [m["porcentaje"] for m in marcas_eje(1200)] == [0, 25, 50, 75, 100]
    assert [m["valor"] for m in marcas_eje(1400)] == [0, 350, 700, 1050, 1400]


@pytest.mark.django_db
def test_corredores():
    Integrante.objects.create(nombre="Carlos", rating=900)
    Integrante.objects.create(nombre="Diego", rating=None)
    Integrante.objects.create(nombre="Daniel", rating=1250)
    resultado = {c.integrante.nombre: (c.porcentaje, c.llego) for c in corredores(Integrante.objects.all(), 1200)}
    assert resultado == {"Carlos": (75.0, False), "Diego": (0.0, False), "Daniel": (100.0, True)}


def test_colores_de_rango():
    assert rango_de(1199).nombre == "Newbie"
    assert rango_de(1200).nombre == "Pupil"
    assert rango_de(1400).nombre == "Specialist"
    assert color_rango(1250) == "#008000"
    assert color_rango(None) == "#000000"
