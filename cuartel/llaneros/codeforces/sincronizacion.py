"""Sincronización de Codeforces -> base de datos.

La usan `python manage.py sync_codeforces` (cron) y el botón "forzar
actualización" del panel. El panel público nunca llama a la API: solo lee lo
que esta sincronización guardó.

Llamadas por corrida (N integrantes con handle válido):
  1 user.info + N user.status + N user.rating + 1 contest.list
  + 1 contest.status por participante del contest más reciente (solo la primera vez).
"""

import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta

from django.db import close_old_connections, transaction
from django.db.models import Q

from llaneros.demo import limpiar_datos_demo
from llaneros.fechas import ahora, desde_unix
from llaneros.models import Configuracion, ContestCF, Integrante, ParticipacionContest, ProblemaResuelto

from .cliente import ClienteCodeforces, ErrorCodeforces, HandleNoEncontrado
from .procesamiento import contests_futuros, primeros_ac, resueltos_en_contest

log = logging.getLogger("llaneros.codeforces")

# Envíos que se piden en una sincronización incremental.
LOTE_INCREMENTAL = 100
# Si una sincronización murió sin soltar el candado, se considera vencido después de esto.
CANDADO_VENCE = timedelta(minutes=20)
VEREDICTOS_PENDIENTES = {None, "", "TESTING"}


@dataclass
class Resultado:
    omitida: bool = False
    errores: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)
    nuevos_resueltos: int = 0
    llamadas: int = 0

    @property
    def ok(self) -> bool:
        return not self.omitida and not self.errores


# --- Candado (evita dos sincronizaciones a la vez: cron + botón) -------------


def tomar_candado() -> bool:
    Configuracion.obtener()
    momento = ahora()
    tomados = Configuracion.objects.filter(pk=1).filter(
        Q(sync_en_curso_desde__isnull=True) | Q(sync_en_curso_desde__lt=momento - CANDADO_VENCE)
    ).update(sync_en_curso_desde=momento, sync_progreso="Iniciando…")
    return tomados == 1


def soltar_candado():
    Configuracion.objects.filter(pk=1).update(sync_en_curso_desde=None, sync_progreso="")


def sync_en_curso() -> bool:
    desde = Configuracion.obtener().sync_en_curso_desde
    return desde is not None and desde >= ahora() - CANDADO_VENCE


def _progreso(mensaje: str):
    log.debug(mensaje)
    Configuracion.objects.filter(pk=1).update(sync_progreso=mensaje[:200])


# --- Pasos ---------------------------------------------------------------------


def _reiniciar_si_cambio_handle(integrante: Integrante):
    """Si el handle cambió desde la última sincronización, se borran sus datos de CF."""
    if integrante.handle_cf.strip().lower() == integrante.handle_sincronizado.strip().lower():
        return
    with transaction.atomic():
        integrante.resueltos.all().delete()
        integrante.participaciones.all().delete()
        integrante.ultimo_envio_id = 0
        integrante.rating = integrante.max_rating = None
        integrante.rango = ""
        integrante.handle_valido = True
        integrante.handle_sincronizado = integrante.handle_cf.strip()
        integrante.save(update_fields=[
            "ultimo_envio_id", "rating", "max_rating", "rango", "handle_valido", "handle_sincronizado",
        ])


def _marcar_invalido(integrante: Integrante, resultado: Resultado):
    integrante.handle_valido = False
    integrante.rating = integrante.max_rating = None
    integrante.rango = ""
    integrante.save(update_fields=["handle_valido", "rating", "max_rating", "rango"])
    resultado.avisos.append(f"{integrante.nombre}: el handle «{integrante.handle_cf}» no existe en Codeforces.")


def _sincronizar_info(cliente, integrantes: list[Integrante], resultado: Resultado) -> list[Integrante] | None:
    """user.info en una sola llamada. Si un handle no existe, se marca y se reintenta sin él."""
    pendientes = list(integrantes)
    while pendientes:
        try:
            usuarios = cliente.user_info([i.handle_cf.strip() for i in pendientes])
        except HandleNoEncontrado as exc:
            malos = [i for i in pendientes if i.handle_cf.strip().lower() == exc.handle.lower()]
            if not malos:  # no debería pasar; evita un ciclo infinito
                resultado.errores.append(str(exc))
                return pendientes
            for integrante in malos:
                _marcar_invalido(integrante, resultado)
                pendientes.remove(integrante)
            continue
        except ErrorCodeforces as exc:
            # Si ni user.info responde, lo más probable es que Codeforces esté caído:
            # se detiene aquí y el panel sigue mostrando los datos guardados.
            resultado.errores.append(f"Codeforces no respondió ({exc}). Se conservan los datos guardados.")
            return None

        momento = ahora()
        for integrante, usuario in zip(pendientes, usuarios, strict=False):
            integrante.rating = usuario.get("rating")
            integrante.max_rating = usuario.get("maxRating")
            integrante.rango = usuario.get("rank", "")
            integrante.handle_valido = True
            integrante.info_actualizada = momento
            integrante.save(update_fields=["rating", "max_rating", "rango", "handle_valido", "info_actualizada"])
        return pendientes
    return []


def _ultimo_id_seguro(envios: list[dict], anterior: int) -> int:
    """Id hasta donde ya no hace falta volver a pedir envíos.

    Si hay envíos todavía en evaluación, no se avanza más allá de ellos: así su
    veredicto final se recoge en la siguiente corrida.
    """
    if not envios:
        return anterior
    pendientes = [e["id"] for e in envios if e.get("verdict") in VEREDICTOS_PENDIENTES]
    if pendientes:
        return max(anterior, min(pendientes) - 1)
    return max(anterior, max(e["id"] for e in envios))


def _sincronizar_envios(cliente, integrante: Integrante, completo: bool) -> int:
    handle = integrante.handle_cf.strip()
    completo = completo or integrante.ultimo_envio_id == 0
    envios: list[dict] = []
    if not completo:
        lote = cliente.user_status(handle, desde=1, cantidad=LOTE_INCREMENTAL)
        if len(lote) == LOTE_INCREMENTAL and min(e["id"] for e in lote) > integrante.ultimo_envio_id:
            completo = True  # más envíos nuevos de los que cupieron en el lote
        else:
            envios = [e for e in lote if e["id"] > integrante.ultimo_envio_id]
    if completo:
        envios = cliente.user_status(handle)

    acs = primeros_ac(envios)
    with transaction.atomic():
        existentes = dict(integrante.resueltos.values_list("clave", "primer_ac"))
        nuevos = [
            ProblemaResuelto(
                integrante=integrante,
                clave=ac.clave,
                nombre=ac.nombre[:200],
                rating_problema=ac.rating,
                primer_ac=ac.momento,
            )
            for ac in acs.values()
            if ac.clave not in existentes
        ]
        ProblemaResuelto.objects.bulk_create(nuevos, batch_size=500)
        # Un AC más antiguo que el guardado (p. ej. tras un rejuzgado) corrige la fecha.
        for ac in acs.values():
            if ac.clave in existentes and ac.momento < existentes[ac.clave]:
                integrante.resueltos.filter(clave=ac.clave).update(primer_ac=ac.momento)
        if completo:
            # La descarga completa es la verdad: se quita lo que ya no tiene AC.
            integrante.resueltos.exclude(clave__in=list(acs.keys())).delete()

        base = 0 if completo else integrante.ultimo_envio_id
        integrante.ultimo_envio_id = _ultimo_id_seguro(envios, base)
        integrante.save(update_fields=["ultimo_envio_id"])
    return len(nuevos)


def _sincronizar_rating(cliente, integrante: Integrante):
    cambios = cliente.user_rating(integrante.handle_cf.strip())
    existentes = {p.contest_id: p for p in integrante.participaciones.all()}
    ids = set()
    with transaction.atomic():
        for c in cambios:
            ids.add(c["contestId"])
            datos = {
                "contest_nombre": c.get("contestName", "")[:200],
                "lugar": c.get("rank"),
                "rating_antes": c["oldRating"],
                "rating_despues": c["newRating"],
                "fecha": desde_unix(c["ratingUpdateTimeSeconds"]),
            }
            actual = existentes.get(c["contestId"])
            if actual is None:
                ParticipacionContest.objects.create(integrante=integrante, contest_id=c["contestId"], **datos)
            elif any(getattr(actual, k) != v for k, v in datos.items()):
                for k, v in datos.items():
                    setattr(actual, k, v)
                actual.save()
        integrante.participaciones.exclude(contest_id__in=ids).delete()


def _completar_ultimo_contest(cliente):
    """Rellena 'resueltos' del contest más reciente (una llamada por participante, una sola vez)."""
    activos = Integrante.objects.activos().filter(handle_valido=True)
    ultima = ParticipacionContest.objects.filter(integrante__in=activos).order_by("-fecha").first()
    if ultima is None:
        return
    faltan = list(
        ParticipacionContest.objects.filter(
            contest_id=ultima.contest_id, integrante__in=activos, resueltos__isnull=True
        ).select_related("integrante")
    )
    if not faltan:
        return
    for p in faltan:
        envios = cliente.contest_status(ultima.contest_id, p.integrante.handle_cf.strip())
        p.resueltos = resueltos_en_contest(envios)
        p.save(update_fields=["resueltos"])


def _sincronizar_contests(cliente):
    futuros = contests_futuros(cliente.contest_list())
    with transaction.atomic():
        for c in futuros:
            ContestCF.objects.update_or_create(
                contest_id=c["id"],
                defaults={
                    "nombre": c.get("name", "")[:200],
                    "inicio": desde_unix(c["startTimeSeconds"]),
                    "duracion_segundos": c.get("durationSeconds", 0),
                },
            )
        ContestCF.objects.exclude(contest_id__in=[c["id"] for c in futuros]).delete()


# --- Punto de entrada --------------------------------------------------------------


def sincronizar(
    cliente: ClienteCodeforces | None = None,
    completo: bool = False,
    avisar: Callable[[str], None] | None = None,
) -> Resultado:
    """Sincroniza todo. Si la API falla, se conservan los datos guardados."""
    if not tomar_candado():
        return Resultado(omitida=True)

    def progreso(mensaje: str):
        _progreso(mensaje)
        if avisar:
            avisar(mensaje)

    resultado = Resultado()
    cliente = cliente or ClienteCodeforces()
    try:
        Configuracion.objects.filter(pk=1).update(ultimo_intento_sync=ahora())
        if borrados := limpiar_datos_demo():
            progreso(f"Se borraron {borrados} registros de demostración.")

        for integrante in Integrante.objects.activos():
            _reiniciar_si_cambio_handle(integrante)
        integrantes = list(Integrante.objects.activos().exclude(handle_cf=""))

        progreso("Consultando ratings (user.info)…")
        validos = _sincronizar_info(cliente, integrantes, resultado)
        if validos is None:
            return resultado

        for integrante in validos:
            try:
                progreso(f"Envíos de {integrante.nombre} (user.status)…")
                resultado.nuevos_resueltos += _sincronizar_envios(cliente, integrante, completo)
                progreso(f"Historial de contests de {integrante.nombre} (user.rating)…")
                _sincronizar_rating(cliente, integrante)
            except HandleNoEncontrado:
                _marcar_invalido(integrante, resultado)
            except ErrorCodeforces as exc:
                resultado.errores.append(f"{integrante.nombre}: {exc}")

        for nombre, paso in (
            ("Resultados del último contest (contest.status)…", _completar_ultimo_contest),
            ("Próximos contests (contest.list)…", _sincronizar_contests),
        ):
            try:
                progreso(nombre)
                paso(cliente)
            except ErrorCodeforces as exc:
                resultado.errores.append(str(exc))
    except Exception as exc:  # error inesperado: se registra y se re-lanza
        log.exception("Error inesperado sincronizando Codeforces")
        resultado.errores.append(f"Error inesperado: {exc.__class__.__name__}: {exc}")
        raise
    finally:
        resultado.llamadas = cliente.llamadas
        cambios = {"ultimo_error_sync": "\n".join(resultado.errores)}
        if not resultado.errores:
            cambios["ultima_sync"] = ahora()
        Configuracion.objects.filter(pk=1).update(**cambios)
        soltar_candado()
    return resultado


def sincronizar_en_segundo_plano(completo: bool = False) -> bool:
    """Lanza la sincronización en un hilo (para el botón del panel).

    Devuelve False si ya hay una sincronización en curso.
    """
    if sync_en_curso():
        return False

    def correr():
        close_old_connections()
        try:
            sincronizar(completo=completo)
        except Exception:
            log.exception("Falló la sincronización en segundo plano")
        finally:
            close_old_connections()

    threading.Thread(target=correr, name="sync-codeforces", daemon=True).start()
    return True
