"""Problemas únicos y primer AC a partir de los envíos de la API."""

from llaneros.codeforces.procesamiento import (
    clave_problema,
    contests_futuros,
    primeros_ac,
    resueltos_en_contest,
)

from .utilidades import cdmx, envio


def test_clave_problema():
    assert clave_problema({"contestId": 1850, "index": "A"}) == "1850A"
    assert clave_problema({"contestId": 1850, "index": "B1"}) == "1850B1"
    assert clave_problema({"problemsetName": "acmsguru", "index": "101"}) == "acmsguru/101"
    assert clave_problema({"name": "sin índice"}) is None


def test_solo_cuentan_los_veredictos_ok():
    envios = [
        envio(1, 1850, "A", cdmx(2026, 11, 1, 10), veredicto="WRONG_ANSWER"),
        envio(2, 1850, "A", cdmx(2026, 11, 1, 11), veredicto="TIME_LIMIT_EXCEEDED"),
        envio(3, 1850, "B", cdmx(2026, 11, 1, 12), veredicto="OK"),
    ]
    assert set(primeros_ac(envios)) == {"1850B"}


def test_un_problema_con_varios_ac_cuenta_una_vez_en_su_primer_ac():
    primero = cdmx(2026, 11, 1, 10)
    envios = [  # la API los da del más reciente al más antiguo
        envio(9, 1850, "A", cdmx(2026, 11, 20, 10)),
        envio(5, 1850, "A", cdmx(2026, 11, 5, 10)),
        envio(1, 1850, "A", primero),
    ]
    acs = primeros_ac(envios)
    assert len(acs) == 1
    assert acs["1850A"].momento == primero
    assert acs["1850A"].envio_id == 1


def test_mismo_indice_en_contests_distintos_son_problemas_distintos():
    envios = [envio(1, 1850, "A", cdmx(2026, 11, 1)), envio(2, 1851, "A", cdmx(2026, 11, 1))]
    assert set(primeros_ac(envios)) == {"1850A", "1851A"}


def test_resueltos_en_contest_solo_cuenta_lo_resuelto_durante_el_contest():
    momento = cdmx(2026, 11, 1, 8, 40)
    envios = [
        envio(1, 2238, "A", momento, tipo="CONTESTANT"),
        envio(2, 2238, "A", momento, tipo="CONTESTANT"),  # mismo problema, otra vez
        envio(3, 2238, "B", momento, tipo="CONTESTANT", veredicto="WRONG_ANSWER"),
        envio(4, 2238, "C", momento, tipo="CONTESTANT"),
        envio(5, 2238, "D", momento, tipo="PRACTICE"),  # upsolving: no cuenta
        envio(6, 2238, "E", momento, tipo="VIRTUAL"),
    ]
    assert resueltos_en_contest(envios) == 2


def test_contests_futuros_filtra_y_ordena():
    contests = [
        {"id": 3, "phase": "BEFORE", "startTimeSeconds": 300},
        {"id": 2, "phase": "FINISHED", "startTimeSeconds": 100},
        {"id": 1, "phase": "BEFORE", "startTimeSeconds": 200},
        {"id": 4, "phase": "CODING", "startTimeSeconds": 50},
    ]
    assert [c["id"] for c in contests_futuros(contests)] == [1, 3]
