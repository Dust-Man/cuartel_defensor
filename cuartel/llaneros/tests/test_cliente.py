"""Cliente HTTP: pausa entre llamadas, reintentos y errores (con httpx.MockTransport)."""

import httpx
import pytest

from llaneros.codeforces.cliente import ClienteCodeforces, ErrorCodeforces, HandleNoEncontrado


def armar(respuestas, pausa=2.0, reintentos=2):
    """Cliente cuyo servidor contesta, en orden, las respuestas dadas."""
    cola = list(respuestas)
    pedidas = []
    esperas = []

    def manejador(request):
        pedidas.append(request)
        r = cola.pop(0)
        if isinstance(r, Exception):
            raise r
        return r

    cliente = ClienteCodeforces(
        base_url="https://cf.test/api",
        pausa=pausa,
        reintentos=reintentos,
        http=httpx.Client(transport=httpx.MockTransport(manejador)),
        dormir=esperas.append,
        reloj=lambda: 0.0,  # el tiempo "no avanza": siempre hay que esperar la pausa
    )
    return cliente, pedidas, esperas


def ok(resultado):
    return httpx.Response(200, json={"status": "OK", "result": resultado})


def fallo(comentario, codigo=400):
    return httpx.Response(codigo, json={"status": "FAILED", "comment": comentario})


def test_respuesta_ok_y_parametros():
    cliente, pedidas, _ = armar([ok([{"handle": "a"}])])
    assert cliente.user_info(["a", "b"]) == [{"handle": "a"}]
    assert pedidas[0].url.path == "/api/user.info"
    assert pedidas[0].url.params["handles"] == "a;b"


def test_respeta_la_pausa_entre_llamadas():
    cliente, _, esperas = armar([ok([]), ok([])], pausa=2.0)
    cliente.user_rating("a")
    cliente.user_rating("b")
    assert esperas == [2.0]


def test_reintenta_ante_503_y_errores_de_red():
    cliente, pedidas, _ = armar(
        [httpx.Response(503), httpx.ConnectTimeout("lento"), ok(["listo"])], reintentos=2
    )
    assert cliente.contest_list() == ["listo"]
    assert len(pedidas) == 3


def test_reintenta_si_se_excede_el_limite_de_llamadas():
    cliente, pedidas, _ = armar([fallo("Call limit exceeded"), ok([])])
    assert cliente.user_rating("a") == []
    assert len(pedidas) == 2


def test_se_rinde_despues_de_los_reintentos():
    cliente, pedidas, _ = armar([httpx.Response(502)] * 3, reintentos=2)
    with pytest.raises(ErrorCodeforces, match="3 intentos"):
        cliente.contest_list()
    assert len(pedidas) == 3


def test_handle_no_encontrado():
    cliente, pedidas, _ = armar([fallo("handles: User with handle handle_daniel not found")])
    with pytest.raises(HandleNoEncontrado) as info:
        cliente.user_info(["handle_daniel"])
    assert info.value.handle == "handle_daniel"
    assert len(pedidas) == 1  # no se reintenta


def test_otros_fallos_no_se_reintentan():
    cliente, pedidas, _ = armar([fallo("contestId: Contest with id 1 has not started")])
    with pytest.raises(ErrorCodeforces, match="has not started"):
        cliente.contest_status(1, "a")
    assert len(pedidas) == 1
