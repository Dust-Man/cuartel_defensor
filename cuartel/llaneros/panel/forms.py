from django import forms

from llaneros.fechas import lunes_de
from llaneros.jueces import lo_cuenta_el_sync, normalizar_url
from llaneros.models import (
    Configuracion,
    ContestManual,
    Integrante,
    ProblemaExterno,
    Recomendacion,
    Recurso,
    Reunion,
    TemaSemana,
)
from llaneros.rangos import RANGOS, rating_de_rango

FORMATO_FECHA_HORA = "%Y-%m-%dT%H:%M"


class FechaHoraInput(forms.DateTimeInput):
    input_type = "datetime-local"

    def __init__(self, **kwargs):
        super().__init__(format=FORMATO_FECHA_HORA, **kwargs)


class FechaInput(forms.DateInput):
    input_type = "date"

    def __init__(self, **kwargs):
        super().__init__(format="%Y-%m-%d", **kwargs)


class ConfiguracionForm(forms.ModelForm):
    meta_rating = forms.IntegerField(
        label="Rating del rango meta",
        min_value=1,
        required=False,
        help_text="Si lo dejas vacío y el rango es de Codeforces, se usa su rating oficial.",
    )

    class Meta:
        model = Configuracion
        fields = ["objetivo", "ritmo_cf", "ritmo_alcumus", "meta_nombre", "meta_rating"]
        labels = {
            "ritmo_cf": "Ritmo diario acordado (Codeforces)",
            "ritmo_alcumus": "Ritmo diario de Alcumus",
            "meta_nombre": "Rango meta de la carrera",
        }
        widgets = {
            "meta_nombre": forms.TextInput(attrs={"list": "rangos-cf"}),
            "ritmo_cf": forms.NumberInput(attrs={"step": "0.5"}),
            "ritmo_alcumus": forms.NumberInput(attrs={"step": "0.5"}),
        }

    rangos = [r.nombre for r in RANGOS[1:]]

    def clean(self):
        datos = super().clean()
        if not datos.get("meta_rating") and datos.get("meta_nombre"):
            rating = rating_de_rango(datos["meta_nombre"])
            if rating is None:
                self.add_error("meta_rating", "Indica el rating de este rango.")
            else:
                datos["meta_rating"] = rating
        return datos


class IntegranteForm(forms.ModelForm):
    class Meta:
        model = Integrante
        fields = ["nombre", "handle_cf", "usuario_alcumus", "orden", "activo"]
        labels = {"handle_cf": "Handle CF", "usuario_alcumus": "Usuario Alcumus"}
        widgets = {"orden": forms.NumberInput(attrs={"style": "width: 4.5em"})}

    def clean_handle_cf(self):
        return self.cleaned_data["handle_cf"].strip()


class ReunionForm(forms.ModelForm):
    class Meta:
        model = Reunion
        fields = ["fecha_hora", "detalles", "enlace"]
        widgets = {
            "fecha_hora": FechaHoraInput(),
            "detalles": forms.Textarea(attrs={"rows": 2}),
            "enlace": forms.URLInput(attrs={"placeholder": "https://meet.google.com/…"}),
        }


class ContestManualForm(forms.ModelForm):
    class Meta:
        model = ContestManual
        fields = ["nombre", "plataforma", "inicio", "enlace", "activo"]
        labels = {"inicio": "Inicio (hora CDMX)"}
        widgets = {
            "inicio": FechaHoraInput(),
            "plataforma": forms.TextInput(attrs={"placeholder": "AtCoder, vJudge…"}),
        }


class TemaSemanaForm(forms.ModelForm):
    class Meta:
        model = TemaSemana
        fields = ["nombre", "semana_inicio", "notas"]
        labels = {"semana_inicio": "Semana (cualquier día; se guarda el lunes)"}
        widgets = {"semana_inicio": FechaInput(), "notas": forms.Textarea(attrs={"rows": 2})}

    def clean_semana_inicio(self):
        lunes = lunes_de(self.cleaned_data["semana_inicio"])
        repetido = TemaSemana.objects.filter(semana_inicio=lunes).exclude(pk=self.instance.pk)
        if repetido.exists():
            raise forms.ValidationError(f"Ya hay un tema para la semana del {lunes:%d/%m/%Y}.")
        return lunes


class RecursoForm(forms.ModelForm):
    class Meta:
        model = Recurso
        fields = ["titulo", "url", "orden"]
        labels = {"titulo": "Título"}
        widgets = {"orden": forms.NumberInput(attrs={"style": "width: 4.5em"})}


class AlcumusForm(forms.Form):
    """Captura de un día de Alcumus (panel y autorreporte). Vacío = borrar el registro."""

    fecha = forms.DateField()
    cantidad = forms.IntegerField(min_value=0, max_value=500, required=False)


def _limpiar_url_externa(url: str) -> str:
    url = normalizar_url(url)
    if lo_cuenta_el_sync(url):
        raise forms.ValidationError(
            "Los problemas de Codeforces se cuentan solos; aquí van los de otros jueces "
            "y los de Codeforces EDU."
        )
    return url


class ProblemaExternoReporteForm(forms.ModelForm):
    """Autorreporte: el integrante viene del token, no del formulario."""

    recomendado = forms.TypedChoiceField(
        label="¿Lo recomiendas?",
        choices=[("si", "Sí"), ("no", "No")],
        coerce=lambda v: v == "si",
        widget=forms.RadioSelect,
    )

    class Meta:
        model = ProblemaExterno
        fields = ["url", "fecha", "recomendado"]
        widgets = {
            "url": forms.URLInput(attrs={"placeholder": "https://atcoder.jp/contests/abc300/tasks/abc300_c"}),
        }

    def __init__(self, *args, integrante, dias_permitidos, **kwargs):
        super().__init__(*args, **kwargs)
        self.integrante = integrante
        self.dias_permitidos = set(dias_permitidos)

    def clean_url(self):
        url = _limpiar_url_externa(self.cleaned_data["url"])
        if ProblemaExterno.objects.filter(integrante=self.integrante, url=url).exists():
            raise forms.ValidationError("Ya habías registrado este problema.")
        return url

    def clean_fecha(self):
        fecha = self.cleaned_data["fecha"]
        if fecha not in self.dias_permitidos:
            raise forms.ValidationError("Elige un día de los últimos 7.")
        return fecha

    def save(self, commit=True):
        self.instance.integrante = self.integrante
        self.instance.origen = "auto"
        return super().save(commit)


class ProblemaExternoAdminForm(forms.ModelForm):
    """Edición desde /panel/ (la unicidad integrante+enlace la valida el modelo)."""

    class Meta:
        model = ProblemaExterno
        fields = ["integrante", "url", "fecha", "recomendado"]
        widgets = {"fecha": FechaInput()}

    def clean_url(self):
        return _limpiar_url_externa(self.cleaned_data["url"])

    def save(self, commit=True):
        if self.instance.pk is None:
            self.instance.origen = "admin"
        return super().save(commit)


class RecomendacionForm(forms.ModelForm):
    """Recomendar un problema desde el enlace personal: el integrante viene del token."""

    class Meta:
        model = Recomendacion
        fields = ["url", "comentario"]
        labels = {"comentario": "¿Por qué lo recomiendas? (opcional)"}
        widgets = {
            "url": forms.URLInput(attrs={"placeholder": "https://codeforces.com/problemset/problem/1850/A"}),
            "comentario": forms.TextInput(attrs={"placeholder": "Buen ejercicio de búsqueda binaria"}),
        }

    def __init__(self, *args, integrante, **kwargs):
        super().__init__(*args, **kwargs)
        self.integrante = integrante

    def clean_url(self):
        url = normalizar_url(self.cleaned_data["url"])
        if Recomendacion.objects.filter(integrante=self.integrante, url=url).exists():
            raise forms.ValidationError("Ya habías recomendado este problema.")
        return url

    def save(self, commit=True):
        self.instance.integrante = self.integrante
        return super().save(commit)


class RecomendacionAdminForm(forms.ModelForm):
    """Edición desde /panel/ (la unicidad integrante+enlace la valida el modelo)."""

    class Meta:
        model = Recomendacion
        fields = ["integrante", "url", "comentario"]

    def clean_url(self):
        return normalizar_url(self.cleaned_data["url"])
