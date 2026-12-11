"""Edición en línea genérica con HTMX.

Cada `Entidad` describe una lista editable (integrantes, reuniones, contests
manuales, recursos de un tema): qué columnas mostrar y con qué formulario se
edita. Las vistas de `views.py` usan esta descripción para:

- mostrar la sección (tabla + formulario para agregar),
- cambiar una fila a modo edición y guardarla sin recargar,
- borrar una fila.
"""

from collections.abc import Callable
from dataclasses import dataclass, field

from django.db import models
from django.forms import ModelForm
from django.urls import reverse
from django.utils import timezone
from django.utils.html import format_html

from llaneros.models import ContestManual, Integrante, ProblemaExterno, Recomendacion, Recurso, Reunion, TemaSemana
from llaneros.fechas import CDMX
from llaneros.rangos import color_rango

from .forms import (
    ContestManualForm,
    IntegranteForm,
    ProblemaExternoAdminForm,
    RecomendacionAdminForm,
    RecursoForm,
    ReunionForm,
)


@dataclass
class Celda:
    texto: str = ""
    enlace: str = ""
    clase: str = ""
    html: str = ""  # contenido ya seguro (format_html)
    copiar: bool = False  # muestra la URL completa en un campo para copiarla
    copiables: list[tuple[str, str]] = field(default_factory=list)  # varias (etiqueta, ruta) para copiar


@dataclass
class Entidad:
    clave: str
    titulo: str
    modelo: type[models.Model]
    formulario: type[ModelForm]
    columnas: list[tuple[str, Callable[[models.Model], Celda]]]
    texto_vacio: str = "Nada por aquí todavía."
    texto_agregar: str = "Agregar"
    confirmar_borrado: str = "¿Seguro que quieres borrarlo?"
    # Para listas que cuelgan de otro objeto (recursos -> tema)
    padre_modelo: type[models.Model] | None = None
    padre_campo: str = ""
    orden: tuple[str, ...] = field(default_factory=tuple)
    acciones: Callable[[models.Model], list[dict]] | None = None
    limite: int | None = None  # filas a mostrar (las más recientes según `orden`)
    relacionados: tuple[str, ...] = field(default_factory=tuple)  # select_related

    def queryset(self, padre=None):
        qs = self.modelo.objects.all()
        if self.relacionados:
            qs = qs.select_related(*self.relacionados)
        if self.padre_modelo is not None:
            qs = qs.filter(**{self.padre_campo: padre})
        if self.orden:
            qs = qs.order_by(*self.orden)
        return qs[: self.limite] if self.limite else qs

    def id_seccion(self, padre=None) -> str:
        return f"crud-{self.clave}" + (f"-{padre.pk}" if padre is not None else "")

    def filas(self, padre=None) -> list[dict]:
        return [self.fila(obj) for obj in self.queryset(padre)]

    def fila(self, obj) -> dict:
        return {
            "obj": obj,
            "celdas": [extraer(obj) for _, extraer in self.columnas],
            "acciones": self.acciones(obj) if self.acciones else [],
        }

    def encabezados(self) -> list[str]:
        return [nombre for nombre, _ in self.columnas]


def _fecha(valor) -> str:
    return timezone.localtime(valor).strftime("%d/%m/%Y %H:%M") if valor else ""


def _celda_rating(i: Integrante) -> Celda:
    if i.rating is None:
        return Celda("—", clase="nota")
    return Celda(html=format_html('<span style="color:{}">{}</span> <span class="nota">{}</span>',
                                  color_rango(i.rating), i.rating, i.rango))


def _celda_handle(i: Integrante) -> Celda:
    if not i.handle_cf:
        return Celda("sin handle", clase="nota")
    if not i.handle_valido:
        return Celda(f"{i.handle_cf} (no existe)", clase="rojo")
    return Celda(i.handle_cf, enlace=f"https://codeforces.com/profile/{i.handle_cf}")


def _acciones_integrante(i: Integrante) -> list[dict]:
    return [{
        "texto": "Nuevos enlaces",
        "url": reverse("panel:regenerar_token", args=[i.pk]),
        "confirmar": f"Los enlaces actuales de {i.nombre} (Alcumus, otros jueces y recomendar) dejarán de funcionar. ¿Continuar?",
    }]


INTEGRANTES = Entidad(
    clave="integrantes",
    titulo="Integrantes",
    modelo=Integrante,
    formulario=IntegranteForm,
    orden=("-activo", "orden", "nombre"),
    columnas=[
        ("Nombre", lambda i: Celda(i.nombre, clase="" if i.activo else "nota")),
        ("Handle CF", _celda_handle),
        ("Rating", _celda_rating),
        ("Alcumus", lambda i: Celda(i.usuario_alcumus or "—", clase="" if i.usuario_alcumus else "nota")),
        ("Activo", lambda i: Celda("sí" if i.activo else "no", clase="verde" if i.activo else "nota")),
        ("Orden", lambda i: Celda(str(i.orden))),
        ("Enlaces de reporte", lambda i: Celda(copiables=[
            ("Alcumus", reverse("reportar_alcumus", args=[i.token_reporte])),
            ("Otros jueces", reverse("reportar_jueces", args=[i.token_reporte])),
            ("Recomendar", reverse("recomendar_problema", args=[i.token_reporte])),
        ])),
    ],
    acciones=_acciones_integrante,
    texto_agregar="Agregar integrante",
    confirmar_borrado="Se borrarán también sus datos de Codeforces y Alcumus. Si solo dejó el equipo, "
                      "mejor desmárcalo como activo. ¿Borrar de todos modos?",
)

REUNIONES = Entidad(
    clave="reuniones",
    titulo="Reuniones",
    modelo=Reunion,
    formulario=ReunionForm,
    orden=("-fecha_hora",),
    columnas=[
        ("Fecha y hora", lambda r: Celda(_fecha(r.fecha_hora),
                                         clase="nota" if r.fecha_hora < timezone.now() else "")),
        ("Detalles", lambda r: Celda(r.detalles)),
        ("Enlace", lambda r: Celda("enlace" if r.enlace else "—", enlace=r.enlace)),
    ],
    texto_vacio="No hay reuniones.",
    texto_agregar="Agregar reunión",
)

CONTESTS = Entidad(
    clave="contests",
    titulo="Contests fijados a mano",
    modelo=ContestManual,
    formulario=ContestManualForm,
    orden=("-inicio",),
    columnas=[
        ("Nombre", lambda c: Celda(c.nombre)),
        ("Plataforma", lambda c: Celda(c.plataforma or "—")),
        ("Inicio", lambda c: Celda(_fecha(c.inicio), clase="nota" if c.inicio < timezone.now() else "")),
        ("Enlace", lambda c: Celda("enlace" if c.enlace else "—", enlace=c.enlace)),
        ("Activo", lambda c: Celda("sí" if c.activo else "no", clase="verde" if c.activo else "nota")),
    ],
    texto_vacio="Ninguno: se muestra el próximo contest de Codeforces.",
    texto_agregar="Fijar contest",
)

RECURSOS = Entidad(
    clave="recursos",
    titulo="Recursos",
    modelo=Recurso,
    formulario=RecursoForm,
    padre_modelo=TemaSemana,
    padre_campo="tema",
    orden=("orden", "id"),
    columnas=[
        ("Título", lambda r: Celda(r.titulo, enlace=r.url)),
        ("Orden", lambda r: Celda(str(r.orden))),
    ],
    texto_vacio="Sin recursos.",
    texto_agregar="Agregar recurso",
)

EXTERNOS = Entidad(
    clave="externos",
    titulo="Problemas de otros jueces",
    modelo=ProblemaExterno,
    formulario=ProblemaExternoAdminForm,
    orden=("-fecha", "-creado"),
    limite=50,
    relacionados=("integrante",),
    columnas=[
        ("Día", lambda p: Celda(p.fecha.strftime("%d/%m/%Y"))),
        ("Integrante", lambda p: Celda(p.integrante.nombre)),
        ("Problema", lambda p: Celda(f"{p.juez} · {p.etiqueta}", enlace=p.url)),
        ("¿Recomendado?", lambda p: Celda("sí ★" if p.recomendado else "no", clase="verde" if p.recomendado else "nota")),
        ("Origen", lambda p: Celda(p.get_origen_display(), clase="nota")),
    ],
    texto_vacio="Nadie ha reportado problemas de otros jueces todavía.",
    texto_agregar="Agregar problema",
)

RECOMENDACIONES = Entidad(
    clave="recomendaciones",
    titulo="Recomendaciones",
    modelo=Recomendacion,
    formulario=RecomendacionAdminForm,
    orden=("-creado",),
    limite=50,
    relacionados=("integrante",),
    columnas=[
        ("Día", lambda r: Celda(r.creado.astimezone(CDMX).strftime("%d/%m/%Y"))),
        ("Integrante", lambda r: Celda(r.integrante.nombre)),
        ("Problema", lambda r: Celda(f"{r.juez} · {r.etiqueta}", enlace=r.url)),
        ("Comentario", lambda r: Celda(r.comentario or "—", clase="" if r.comentario else "nota")),
    ],
    texto_vacio="Nadie ha recomendado problemas todavía.",
    texto_agregar="Agregar recomendación",
    confirmar_borrado="¿Quitar esta recomendación del panel público?",
)

ENTIDADES = {e.clave: e for e in (INTEGRANTES, REUNIONES, CONTESTS, RECURSOS, EXTERNOS, RECOMENDACIONES)}
