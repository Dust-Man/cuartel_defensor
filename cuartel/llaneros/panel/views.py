from datetime import date, timedelta
from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.http import Http404, HttpResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.http import require_GET, require_POST

from llaneros import alcumus
from llaneros.codeforces import sincronizacion
from llaneros.fechas import hoy_cdmx, lunes_de
from llaneros.models import Configuracion, Integrante, RegistroAlcumus, TemaSemana

from .crud import ENTIDADES
from .forms import AlcumusForm, ConfiguracionForm, TemaSemanaForm

INICIO = "llaneros/panel/inicio.html"
CRUD = "llaneros/panel/_crud.html"


def staff_requerido(vista):
    """login_required + is_staff. En peticiones HTMX redirige la página completa al login."""

    @wraps(vista)
    def envoltura(request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            return vista(request, *args, **kwargs)
        if request.user.is_authenticated:  # sesión válida pero sin permisos: no redirigir (evita un ciclo)
            return HttpResponseForbidden("Tu cuenta no tiene permiso de staff para usar el panel.")
        login = reverse("panel:login")
        if request.htmx:
            respuesta = HttpResponse(status=204)
            respuesta["HX-Redirect"] = f"{login}?next={reverse('panel:inicio')}"
            return respuesta
        return redirect_to_login(request.get_full_path(), login)

    return envoltura


# --- Página principal --------------------------------------------------------------


@staff_requerido
@require_GET
def inicio(request):
    contexto = {}
    contexto.update(_contexto_config())
    contexto.update(_contexto_tema(request.GET.get("tema")))
    contexto.update(_contexto_alcumus(request.GET.get("semana")))
    contexto.update(_contexto_sync())
    contexto["secciones_crud"] = [
        _contexto_crud(ENTIDADES[clave]) for clave in ("integrantes", "externos", "recomendaciones", "reuniones", "contests")
    ]
    return render(request, INICIO, contexto)


# --- Configuración general -------------------------------------------------------


def _contexto_config(form=None, guardado=False):
    return {"form_config": form or ConfiguracionForm(instance=Configuracion.obtener()),
            "config_guardado": guardado}


@staff_requerido
@require_POST
def config(request):
    form = ConfiguracionForm(request.POST, instance=Configuracion.obtener())
    guardado = form.is_valid()
    if guardado:
        form.save()
        form = None
    return render(request, f"{INICIO}#config", _contexto_config(form, guardado))


# --- Listas editables en línea ------------------------------------------------------


def _entidad(clave):
    try:
        return ENTIDADES[clave]
    except KeyError:
        raise Http404 from None


def _padre(entidad, valor):
    if entidad.padre_modelo is None:
        return None
    return get_object_or_404(entidad.padre_modelo, pk=valor)


def _contexto_crud(entidad, padre=None, form_nuevo=None):
    return {
        "entidad": entidad,
        "padre": padre,
        "id_seccion": entidad.id_seccion(padre),
        "filas": entidad.filas(padre),
        "form_nuevo": form_nuevo or entidad.formulario(prefix="nuevo"),
    }


def _render_seccion(request, entidad, padre=None, form_nuevo=None):
    return render(request, f"{CRUD}#seccion", {"s": _contexto_crud(entidad, padre, form_nuevo)})


@staff_requerido
@require_POST
def crud_crear(request, clave):
    entidad = _entidad(clave)
    padre = _padre(entidad, request.POST.get("padre"))
    form = entidad.formulario(request.POST, prefix="nuevo")
    if not form.is_valid():
        return _render_seccion(request, entidad, padre, form)
    obj = form.save(commit=False)
    if padre is not None:
        setattr(obj, entidad.padre_campo, padre)
    obj.save()
    return _render_seccion(request, entidad, padre)


def _objeto(entidad, pk):
    return get_object_or_404(entidad.modelo, pk=pk)


def _render_fila(request, entidad, obj):
    return render(request, f"{CRUD}#fila", {"entidad": entidad, "fila": entidad.fila(obj)})


def _render_fila_form(request, entidad, obj, form):
    return render(request, f"{CRUD}#fila_form", {"entidad": entidad, "obj": obj, "form": form})


@staff_requerido
@require_GET
def crud_fila(request, clave, pk):
    entidad = _entidad(clave)
    return _render_fila(request, entidad, _objeto(entidad, pk))


@staff_requerido
@require_GET
def crud_editar(request, clave, pk):
    entidad = _entidad(clave)
    obj = _objeto(entidad, pk)
    return _render_fila_form(request, entidad, obj, entidad.formulario(instance=obj, prefix=f"e{pk}"))


@staff_requerido
@require_POST
def crud_guardar(request, clave, pk):
    entidad = _entidad(clave)
    obj = _objeto(entidad, pk)
    form = entidad.formulario(request.POST, instance=obj, prefix=f"e{pk}")
    if not form.is_valid():
        return _render_fila_form(request, entidad, obj, form)
    return _render_fila(request, entidad, form.save())


@staff_requerido
@require_POST
def crud_borrar(request, clave, pk):
    entidad = _entidad(clave)
    obj = _objeto(entidad, pk)
    padre = getattr(obj, entidad.padre_campo) if entidad.padre_modelo else None
    obj.delete()
    return _render_seccion(request, entidad, padre)


@staff_requerido
@require_POST
def regenerar_token(request, pk):
    integrante = get_object_or_404(Integrante, pk=pk)
    integrante.regenerar_token()
    return _render_fila(request, ENTIDADES["integrantes"], integrante)


# --- Tema de la semana (con historial y recursos) -----------------------------------


def _contexto_tema(tema_pk=None, form=None, form_nuevo=None, guardado=False):
    temas = list(TemaSemana.objects.all())
    seleccionado = None
    if tema_pk:
        seleccionado = next((t for t in temas if str(t.pk) == str(tema_pk)), None)
    if seleccionado is None:
        hoy = hoy_cdmx()
        seleccionado = next((t for t in temas if t.semana_inicio <= hoy), temas[0] if temas else None)
    lunes = lunes_de(hoy_cdmx())
    siguiente = lunes if not any(t.semana_inicio == lunes for t in temas) else lunes + timedelta(days=7)
    return {
        "temas": temas,
        "tema": seleccionado,
        "form_tema": form or (TemaSemanaForm(instance=seleccionado, prefix="tema") if seleccionado else None),
        "form_tema_nuevo": form_nuevo or TemaSemanaForm(prefix="tema_nuevo", initial={"semana_inicio": siguiente}),
        "tema_guardado": guardado,
        "recursos": _contexto_crud(ENTIDADES["recursos"], seleccionado) if seleccionado else None,
        "semana_actual": lunes,
    }


@staff_requerido
@require_GET
def tema(request):
    return render(request, f"{INICIO}#tema", _contexto_tema(request.GET.get("tema")))


@staff_requerido
@require_POST
def tema_guardar(request, pk):
    tema = get_object_or_404(TemaSemana, pk=pk)
    form = TemaSemanaForm(request.POST, instance=tema, prefix="tema")
    if not form.is_valid():
        return render(request, f"{INICIO}#tema", _contexto_tema(pk, form=form))
    form.save()
    return render(request, f"{INICIO}#tema", _contexto_tema(pk, guardado=True))


@staff_requerido
@require_POST
def tema_crear(request):
    form = TemaSemanaForm(request.POST, prefix="tema_nuevo")
    if not form.is_valid():
        return render(request, f"{INICIO}#tema", _contexto_tema(form_nuevo=form))
    nuevo = form.save()
    return render(request, f"{INICIO}#tema", _contexto_tema(nuevo.pk, guardado=True))


@staff_requerido
@require_POST
def tema_borrar(request, pk):
    get_object_or_404(TemaSemana, pk=pk).delete()
    return render(request, f"{INICIO}#tema", _contexto_tema())


# --- Alcumus -------------------------------------------------------------------------


def _parsear_lunes(valor) -> date:
    try:
        return lunes_de(date.fromisoformat(valor))
    except (TypeError, ValueError):
        return lunes_de(hoy_cdmx())


def _contexto_alcumus(semana=None):
    lunes = _parsear_lunes(semana)
    dias = [lunes + timedelta(days=i) for i in range(7)]
    integrantes = list(Integrante.objects.activos())
    registros = {
        (r.integrante_id, r.fecha): r
        for r in RegistroAlcumus.objects.filter(integrante__in=integrantes, fecha__gte=dias[0], fecha__lte=dias[-1])
    }
    filas = []
    for integrante in integrantes:
        celdas = [{"integrante": integrante, "fecha": d, "registro": registros.get((integrante.pk, d))} for d in dias]
        total = sum(c["registro"].cantidad for c in celdas if c["registro"])
        filas.append({"integrante": integrante, "celdas": celdas, "total": total})
    return {
        "alc_lunes": lunes,
        "alc_dias": dias,
        "alc_filas": filas,
        "alc_anterior": lunes - timedelta(days=7),
        "alc_siguiente": lunes + timedelta(days=7),
        "alc_es_actual": lunes == lunes_de(hoy_cdmx()),
        "hoy": hoy_cdmx(),
    }


@staff_requerido
@require_GET
def alcumus_semana(request):
    return render(request, f"{INICIO}#alcumus", _contexto_alcumus(request.GET.get("semana")))


def guardar_alcumus(integrante, form, origen) -> RegistroAlcumus | None:
    fuente = alcumus.fuente()
    fecha, cantidad = form.cleaned_data["fecha"], form.cleaned_data["cantidad"]
    if cantidad is None:
        fuente.borrar(integrante, fecha)
        return None
    fuente.registrar(integrante, fecha, cantidad, origen)
    return RegistroAlcumus.objects.get(integrante=integrante, fecha=fecha)


@staff_requerido
@require_POST
def alcumus_celda(request, integrante_pk):
    integrante = get_object_or_404(Integrante, pk=integrante_pk)
    form = AlcumusForm(request.POST)
    if not form.is_valid():
        try:
            fecha = date.fromisoformat(request.POST.get("fecha", ""))
        except ValueError:
            fecha = hoy_cdmx()
        return render(request, f"{INICIO}#celda_alcumus", {
            "c": {"integrante": integrante, "fecha": fecha, "registro": None},
            "error": "Número inválido",
            "hoy": hoy_cdmx(),
        })
    registro = guardar_alcumus(integrante, form, RegistroAlcumus.Origen.ADMIN)
    lunes = lunes_de(form.cleaned_data["fecha"])
    total = alcumus.fuente().total(integrante, lunes, lunes + timedelta(days=6))
    return render(request, f"{INICIO}#celda_alcumus", {
        "c": {"integrante": integrante, "fecha": form.cleaned_data["fecha"], "registro": registro},
        "guardado": True,
        "hoy": hoy_cdmx(),
        "total_oob": total,  # se reemplaza también el total de la fila (hx-swap-oob)
    })


# --- Sincronización con Codeforces -------------------------------------------------


def _contexto_sync(mensaje=""):
    config = Configuracion.obtener()
    return {"sync": config, "sync_en_curso": sincronizacion.sync_en_curso(), "sync_mensaje": mensaje}


@staff_requerido
@require_GET
def sync_estado(request):
    return render(request, f"{INICIO}#sync", _contexto_sync())


@staff_requerido
@require_POST
def sync_forzar(request):
    completo = request.POST.get("completo") == "1"
    if sincronizacion.sincronizar_en_segundo_plano(completo=completo):
        mensaje = "Actualización iniciada."
    else:
        mensaje = "Ya hay una actualización en curso."
    contexto = _contexto_sync(mensaje)
    contexto["sync_en_curso"] = True
    return render(request, f"{INICIO}#sync", contexto)
