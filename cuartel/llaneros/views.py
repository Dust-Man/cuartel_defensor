from datetime import timedelta

from django.db import connection
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import secciones
from .fechas import hoy_cdmx
from .models import Integrante, ProblemaExterno, Recomendacion, RegistroAlcumus, TemaSemana
from .panel.forms import AlcumusForm, ProblemaExternoReporteForm, RecomendacionForm
from .panel.views import guardar_alcumus

DIAS_AUTORREPORTE = 7
DIAS_HISTORIAL_JUECES = 30

PANEL = "llaneros/panel.html"


@never_cache
def health(request):
    """Verificación ligera para deploy.sh, Docker y monitoreo: ¿responde Django y la base?"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "error", "db": False}, status=503)
    return JsonResponse({"status": "ok"})


def panel_publico(request):
    return render(request, PANEL, secciones.pagina_completa())


def parcial_integrantes(request):
    return render(request, f"{PANEL}#integrantes", secciones.seccion_integrantes())


def parcial_carrera(request):
    return render(request, f"{PANEL}#carrera", secciones.seccion_carrera())


def parcial_contests(request):
    return render(request, f"{PANEL}#contests", secciones.seccion_contests())


def parcial_estado(request):
    return render(request, f"{PANEL}#estado", secciones.seccion_estado())


def temas(request):
    return render(
        request,
        "llaneros/temas.html",
        {"temas": TemaSemana.objects.prefetch_related("recursos")},
    )


def _integrante_por_token(token) -> Integrante:
    return get_object_or_404(Integrante, token_reporte=token, activo=True)


def _dias_permitidos(hoy):
    return {hoy - timedelta(days=i) for i in range(DIAS_AUTORREPORTE)}


@never_cache
def reportar_alcumus(request, token):
    """Enlace personal (con token secreto) para reportar Alcumus sin iniciar sesión."""
    integrante = _integrante_por_token(token)
    hoy = hoy_cdmx()
    permitidos = _dias_permitidos(hoy)
    mensaje = error = ""
    if request.method == "POST":
        form = AlcumusForm(request.POST)
        if form.is_valid() and form.cleaned_data["fecha"] in permitidos:
            guardar_alcumus(integrante, form, RegistroAlcumus.Origen.AUTORREPORTE)
            mensaje = "¡Guardado!"
        else:
            error = "Revisa el número (y que la fecha sea de los últimos 7 días)."
    registros = {
        r.fecha: r.cantidad
        for r in integrante.registros_alcumus.filter(fecha__gte=min(permitidos))
    }
    dias = [{"fecha": d, "cantidad": registros.get(d)} for d in sorted(permitidos, reverse=True)]
    contexto = {"integrante": integrante, "dias": dias, "hoy": hoy, "mensaje": mensaje, "error": error}
    plantilla = "llaneros/reportar.html#formulario" if request.htmx else "llaneros/reportar.html"
    return render(request, plantilla, contexto)


def _contexto_jueces(integrante, form, mensaje=""):
    hoy = hoy_cdmx()
    recientes = integrante.externos.filter(fecha__gte=hoy - timedelta(days=DIAS_HISTORIAL_JUECES - 1))
    return {
        "integrante": integrante,
        "form": form,
        "hoy": hoy,
        "dias": sorted(_dias_permitidos(hoy), reverse=True),
        "recientes": recientes,
        "editable_desde": min(_dias_permitidos(hoy)),
        "mensaje": mensaje,
        "dias_historial": DIAS_HISTORIAL_JUECES,
    }


def _render_jueces(request, contexto):
    plantilla = "llaneros/reportar_jueces.html#formulario" if request.htmx else "llaneros/reportar_jueces.html"
    return render(request, plantilla, contexto)


@never_cache
def reportar_jueces(request, token):
    """Enlace personal para reportar problemas de jueces distintos a Codeforces."""
    integrante = _integrante_por_token(token)
    permitidos = _dias_permitidos(hoy_cdmx())

    def nuevo(data=None):
        return ProblemaExternoReporteForm(
            data, integrante=integrante, dias_permitidos=permitidos, initial={"fecha": hoy_cdmx()}
        )

    mensaje = ""
    form = nuevo()
    if request.method == "POST":
        form = nuevo(request.POST)
        if form.is_valid():
            problema = form.save()
            mensaje = f"¡Guardado! {problema.juez} · {problema.etiqueta}"
            form = nuevo()
    return _render_jueces(request, _contexto_jueces(integrante, form, mensaje))


@never_cache
@require_POST
def quitar_problema_externo(request, token, pk):
    """El integrante puede quitar lo que reportó, si es de los últimos 7 días."""
    integrante = _integrante_por_token(token)
    problema = get_object_or_404(ProblemaExterno, pk=pk, integrante=integrante)
    permitidos = _dias_permitidos(hoy_cdmx())
    mensaje = ""
    if problema.fecha in permitidos:
        problema.delete()
        mensaje = "Quitado."
    form = ProblemaExternoReporteForm(integrante=integrante, dias_permitidos=permitidos,
                                      initial={"fecha": hoy_cdmx()})
    return _render_jueces(request, _contexto_jueces(integrante, form, mensaje))


# --- Recomendar un problema --------------------------------------------------------


def _render_recomendar(request, integrante, form, mensaje=""):
    contexto = {
        "integrante": integrante,
        "form": form,
        "mias": integrante.recomendaciones.all(),
        "mensaje": mensaje,
    }
    plantilla = "llaneros/recomendar.html#formulario" if request.htmx else "llaneros/recomendar.html"
    return render(request, plantilla, contexto)


@never_cache
def recomendar_problema(request, token):
    """Enlace personal para recomendar un problema de cualquier juez (no suma a los resueltos)."""
    integrante = _integrante_por_token(token)
    form = RecomendacionForm(integrante=integrante)
    mensaje = ""
    if request.method == "POST":
        form = RecomendacionForm(request.POST, integrante=integrante)
        if form.is_valid():
            recomendacion = form.save()
            mensaje = f"¡Recomendado! {recomendacion.juez} · {recomendacion.etiqueta}"
            form = RecomendacionForm(integrante=integrante)
    return _render_recomendar(request, integrante, form, mensaje)


@never_cache
@require_POST
def quitar_recomendacion(request, token, pk):
    """El integrante puede quitar sus recomendaciones cuando quiera."""
    integrante = _integrante_por_token(token)
    get_object_or_404(Recomendacion, pk=pk, integrante=integrante).delete()
    return _render_recomendar(request, integrante, RecomendacionForm(integrante=integrante), "Quitada.")
