"""Sincronización con un cliente de Codeforces falso (sin red)."""

from datetime import date, timedelta

import pytest

from llaneros.codeforces.sincronizacion import sincronizar, tomar_candado
from llaneros.demo import PREFIJO_DEMO
from llaneros.estadisticas import contar_resueltos
from llaneros.fechas import ahora
from llaneros.models import Configuracion, ContestCF, Integrante, ParticipacionContest, ProblemaResuelto

from .utilidades import ClienteFalso, cdmx, envio, unix

pytestmark = pytest.mark.django_db


@pytest.fixture
def carlos():
    return Integrante.objects.create(nombre="Carlos", handle_cf="carlosgaelhp")


@pytest.fixture
def cliente():
    return ClienteFalso(
        usuarios={"carlosgaelhp": {"rating": 812, "maxRating": 850, "rank": "newbie"}},
        envios={
            "carlosgaelhp": [
                envio(1, 1850, "A", cdmx(2026, 11, 29, 23, 30)),  # domingo en CDMX
                envio(2, 1850, "A", cdmx(2026, 11, 30, 9, 0)),  # repetido
                envio(3, 1850, "B", cdmx(2026, 11, 30, 10, 0), veredicto="WRONG_ANSWER"),
                envio(4, 1850, "C", cdmx(2026, 11, 30, 11, 0)),
            ]
        },
    )


def claves(integrante):
    return set(integrante.resueltos.values_list("clave", flat=True))


def test_primera_sincronizacion(carlos, cliente):
    resultado = sincronizar(cliente)

    assert resultado.ok
    carlos.refresh_from_db()
    assert carlos.rating == 812 and carlos.rango == "newbie" and carlos.handle_valido
    assert claves(carlos) == {"1850A", "1850C"}
    # 1850A cuenta el domingo (primer AC), no el lunes.
    assert contar_resueltos(carlos, date(2026, 11, 29), date(2026, 11, 29)) == 1
    assert contar_resueltos(carlos, date(2026, 11, 30), date(2026, 11, 30)) == 1
    assert carlos.ultimo_envio_id == 4
    config = Configuracion.obtener()
    assert config.ultima_sync is not None and config.ultimo_error_sync == ""
    assert config.sync_en_curso_desde is None  # soltó el candado


def test_incremental_no_cuenta_dos_veces_un_problema_ya_resuelto(carlos, cliente):
    sincronizar(cliente)
    cliente.envios["carlosgaelhp"].append(envio(5, 1850, "A", cdmx(2026, 12, 2, 10)))  # otro AC
    cliente.envios["carlosgaelhp"].append(envio(6, 1850, "D", cdmx(2026, 12, 2, 11)))

    resultado = sincronizar(cliente)

    assert resultado.nuevos_resueltos == 1
    assert ProblemaResuelto.objects.filter(integrante=carlos, clave="1850A").count() == 1
    assert carlos.resueltos.get(clave="1850A").primer_ac == cdmx(2026, 11, 29, 23, 30)
    # La segunda corrida pidió solo un lote de envíos recientes.
    assert ("user.status", "carlosgaelhp", 1, 100) in cliente.registro


def test_envio_en_evaluacion_se_recoge_en_la_siguiente_corrida(carlos, cliente):
    sincronizar(cliente)
    pendiente = envio(5, 1850, "E", cdmx(2026, 12, 2, 10), veredicto="TESTING")
    cliente.envios["carlosgaelhp"].append(pendiente)
    sincronizar(cliente)
    carlos.refresh_from_db()
    assert carlos.ultimo_envio_id == 4  # no avanza más allá del pendiente

    pendiente["verdict"] = "OK"
    sincronizar(cliente)
    assert "1850E" in claves(carlos)


def test_handle_inexistente_se_marca_y_los_demas_siguen(carlos, cliente):
    daniel = Integrante.objects.create(nombre="Daniel", handle_cf="handle_daniel", rating=999)

    resultado = sincronizar(cliente)

    assert resultado.ok  # un handle mal capturado no es una falla de la API
    daniel.refresh_from_db()
    assert daniel.handle_valido is False and daniel.rating is None
    assert any("handle_daniel" in a for a in resultado.avisos)
    assert claves(carlos) == {"1850A", "1850C"}


def test_si_la_api_falla_se_conservan_los_datos(carlos, cliente):
    sincronizar(cliente)
    primera = Configuracion.obtener().ultima_sync
    cliente.falla_en.add("user.info")

    resultado = sincronizar(cliente)

    assert not resultado.ok
    config = Configuracion.obtener()
    assert config.ultima_sync == primera
    assert "no respondió" in config.ultimo_error_sync
    assert claves(carlos) == {"1850A", "1850C"}
    carlos.refresh_from_db()
    assert carlos.rating == 812

    cliente.falla_en.clear()
    assert sincronizar(cliente).ok
    assert Configuracion.obtener().ultimo_error_sync == ""


def test_cambio_de_handle_reinicia_los_datos(carlos, cliente):
    sincronizar(cliente)
    cliente.usuarios["nuevo_handle"] = {"rating": 1000, "rank": "newbie"}
    cliente.envios["nuevo_handle"] = [envio(10, 1900, "A", cdmx(2026, 11, 30, 12))]
    carlos.handle_cf = "nuevo_handle"
    carlos.save()

    sincronizar(cliente)

    carlos.refresh_from_db()
    assert claves(carlos) == {"1900A"}
    assert carlos.rating == 1000 and carlos.handle_sincronizado == "nuevo_handle"


def test_sincronizar_borra_los_datos_demo(carlos, cliente):
    ProblemaResuelto.objects.create(integrante=carlos, clave=f"{PREFIJO_DEMO}1", primer_ac=ahora())
    sincronizar(cliente)
    assert not ProblemaResuelto.objects.filter(clave__startswith=PREFIJO_DEMO).exists()


def test_historial_de_rating_y_resueltos_del_ultimo_contest(carlos, cliente):
    diego = Integrante.objects.create(nombre="Diego", handle_cf="diego")
    cliente.usuarios["diego"] = {"rating": 1100, "rank": "newbie"}
    cliente.ratings = {
        "carlosgaelhp": [
            {"contestId": 2000, "contestName": "Round A", "rank": 5000, "oldRating": 700,
             "newRating": 760, "ratingUpdateTimeSeconds": unix(cdmx(2026, 11, 1, 12))},
            {"contestId": 2010, "contestName": "Round B", "rank": 3100, "oldRating": 760,
             "newRating": 812, "ratingUpdateTimeSeconds": unix(cdmx(2026, 11, 20, 12))},
        ],
        "diego": [
            {"contestId": 2000, "contestName": "Round A", "rank": 2000, "oldRating": 1050,
             "newRating": 1100, "ratingUpdateTimeSeconds": unix(cdmx(2026, 11, 1, 12))},
        ],
    }
    durante = cdmx(2026, 11, 20, 9)
    cliente.en_contest = {
        (2010, "carlosgaelhp"): [
            envio(50, 2010, "A", durante, tipo="CONTESTANT"),
            envio(51, 2010, "B", durante, tipo="CONTESTANT"),
            envio(52, 2010, "C", durante, tipo="CONTESTANT", veredicto="WRONG_ANSWER"),
        ]
    }

    sincronizar(cliente)

    ultima = ParticipacionContest.objects.get(integrante=carlos, contest_id=2010)
    assert (ultima.lugar, ultima.resueltos, ultima.cambio, ultima.rating_despues) == (3100, 2, 52, 812)
    # Solo se consultó el contest más reciente, y solo a quien participó en él.
    consultas = [r for r in cliente.registro if r[0] == "contest.status"]
    assert consultas == [("contest.status", 2010, "carlosgaelhp")]
    assert not diego.participaciones.filter(contest_id=2010).exists()

    # Ya guardado, la siguiente corrida no vuelve a consultarlo.
    sincronizar(cliente)
    assert len([r for r in cliente.registro if r[0] == "contest.status"]) == 1


def test_cache_de_proximos_contests(carlos, cliente):
    ContestCF.objects.create(contest_id=1, nombre="Viejo", inicio=ahora() - timedelta(days=1))
    futuro = ahora() + timedelta(days=2)
    cliente.contests = [
        {"id": 2100, "name": "Codeforces Round (Div. 3)", "phase": "BEFORE",
         "startTimeSeconds": unix(futuro), "durationSeconds": 8100},
        {"id": 2000, "name": "Terminado", "phase": "FINISHED", "startTimeSeconds": 1},
    ]
    sincronizar(cliente)
    assert list(ContestCF.objects.values_list("contest_id", flat=True)) == [2100]


def test_no_corren_dos_sincronizaciones_a_la_vez(carlos, cliente):
    assert tomar_candado()
    resultado = sincronizar(cliente)
    assert resultado.omitida
    assert cliente.llamadas == 0
