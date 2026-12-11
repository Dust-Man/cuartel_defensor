import secrets

from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone


def nuevo_token() -> str:
    return secrets.token_urlsafe(24)


class Configuracion(models.Model):
    """Registro único con todo lo que el boceto muestra como texto fijo."""

    objetivo = models.CharField(max_length=200, default="Clasificar al nacional de ICPC 2027")
    ritmo_cf = models.DecimalField(
        "ritmo promedio diario acordado (Codeforces)",
        max_digits=5, decimal_places=1, default=3, validators=[MinValueValidator(0)],
    )
    ritmo_alcumus = models.DecimalField(
        "ritmo diario de Alcumus",
        max_digits=5, decimal_places=1, default=5, validators=[MinValueValidator(0)],
    )
    meta_nombre = models.CharField("rango meta", max_length=40, default="Pupil")
    meta_rating = models.PositiveIntegerField("rating del rango meta", default=1200)

    # Estado de la sincronización con Codeforces
    ultima_sync = models.DateTimeField("última sincronización exitosa", null=True, blank=True)
    ultimo_intento_sync = models.DateTimeField(null=True, blank=True)
    ultimo_error_sync = models.TextField(blank=True)
    sync_en_curso_desde = models.DateTimeField(null=True, blank=True)
    sync_progreso = models.CharField(max_length=200, blank=True)

    class Meta:
        verbose_name = "configuración"
        verbose_name_plural = "configuración"

    def __str__(self):
        return "Configuración general"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def obtener(cls) -> "Configuracion":
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class IntegranteQuerySet(models.QuerySet):
    def activos(self):
        return self.filter(activo=True)


class Integrante(models.Model):
    nombre = models.CharField(max_length=60)
    handle_cf = models.CharField("handle de Codeforces", max_length=40, blank=True)
    usuario_alcumus = models.CharField("usuario de Alcumus", max_length=60, blank=True)
    activo = models.BooleanField(default=True)
    orden = models.PositiveSmallIntegerField(default=0)
    token_reporte = models.CharField(max_length=64, unique=True, default=nuevo_token, editable=False)

    # Caché de user.info
    rating = models.IntegerField(null=True, blank=True)
    max_rating = models.IntegerField(null=True, blank=True)
    rango = models.CharField(max_length=40, blank=True)
    handle_valido = models.BooleanField(default=True)
    info_actualizada = models.DateTimeField(null=True, blank=True)
    handle_sincronizado = models.CharField(
        max_length=40, blank=True,
        help_text="Handle con el que se descargaron los datos; si cambia, se vuelven a descargar.",
    )
    ultimo_envio_id = models.BigIntegerField(
        default=0, help_text="Id del envío más reciente ya procesado (sincronización incremental)."
    )

    objects = IntegranteQuerySet.as_manager()

    class Meta:
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre

    def regenerar_token(self):
        self.token_reporte = nuevo_token()
        self.save(update_fields=["token_reporte"])


class ProblemaResuelto(models.Model):
    """Un problema único resuelto por un integrante, con la fecha de su PRIMER AC."""

    integrante = models.ForeignKey(Integrante, on_delete=models.CASCADE, related_name="resueltos")
    clave = models.CharField(max_length=64, help_text="contestId + index, p. ej. '1850A'.")
    nombre = models.CharField(max_length=200, blank=True)
    rating_problema = models.PositiveIntegerField(null=True, blank=True)
    primer_ac = models.DateTimeField(db_index=True)

    class Meta:
        verbose_name = "problema resuelto"
        verbose_name_plural = "problemas resueltos"
        ordering = ["-primer_ac"]
        constraints = [
            models.UniqueConstraint(fields=["integrante", "clave"], name="problema_unico_por_integrante"),
        ]

    def __str__(self):
        return f"{self.integrante} · {self.clave}"


class ParticipacionContest(models.Model):
    """Resultado de un integrante en un contest rated (de user.rating + contest.standings)."""

    integrante = models.ForeignKey(Integrante, on_delete=models.CASCADE, related_name="participaciones")
    contest_id = models.PositiveIntegerField()
    contest_nombre = models.CharField(max_length=200)
    lugar = models.PositiveIntegerField(null=True, blank=True)
    resueltos = models.PositiveSmallIntegerField(null=True, blank=True)
    rating_antes = models.IntegerField()
    rating_despues = models.IntegerField()
    fecha = models.DateTimeField(help_text="Momento en que se actualizó el rating.")

    class Meta:
        verbose_name = "participación en contest"
        verbose_name_plural = "participaciones en contests"
        ordering = ["-fecha"]
        constraints = [
            models.UniqueConstraint(fields=["integrante", "contest_id"], name="participacion_unica"),
        ]

    def __str__(self):
        return f"{self.integrante} · {self.contest_nombre}"

    @property
    def cambio(self) -> int:
        return self.rating_despues - self.rating_antes


class ContestCF(models.Model):
    """Caché de los contests futuros de Codeforces (contest.list, phase=BEFORE)."""

    contest_id = models.PositiveIntegerField(unique=True)
    nombre = models.CharField(max_length=200)
    inicio = models.DateTimeField()
    duracion_segundos = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "contest de Codeforces (caché)"
        verbose_name_plural = "contests de Codeforces (caché)"
        ordering = ["inicio"]

    def __str__(self):
        return self.nombre

    @property
    def enlace(self) -> str:
        return f"https://codeforces.com/contests/{self.contest_id}"


class ContestManual(models.Model):
    """Contest fijado a mano desde admin; tiene prioridad sobre el automático."""

    nombre = models.CharField(max_length=200)
    plataforma = models.CharField(max_length=60, blank=True)
    inicio = models.DateTimeField()
    enlace = models.URLField(blank=True)
    activo = models.BooleanField(default=True)

    class Meta:
        verbose_name = "contest manual"
        verbose_name_plural = "contests manuales"
        ordering = ["inicio"]

    def __str__(self):
        return self.nombre


class Reunion(models.Model):
    fecha_hora = models.DateTimeField("fecha y hora")
    detalles = models.TextField(blank=True)
    enlace = models.URLField(blank=True)

    class Meta:
        verbose_name = "reunión"
        verbose_name_plural = "reuniones"
        ordering = ["-fecha_hora"]

    def __str__(self):
        return f"Reunión {timezone.localtime(self.fecha_hora):%Y-%m-%d %H:%M}"


class TemaSemana(models.Model):
    nombre = models.CharField(max_length=120)
    semana_inicio = models.DateField("semana (lunes)", unique=True)
    notas = models.TextField(blank=True)

    class Meta:
        verbose_name = "tema de la semana"
        verbose_name_plural = "temas de la semana"
        ordering = ["-semana_inicio"]

    def __str__(self):
        return f"{self.nombre} ({self.semana_inicio:%d/%m/%Y})"


class Recurso(models.Model):
    tema = models.ForeignKey(TemaSemana, on_delete=models.CASCADE, related_name="recursos")
    titulo = models.CharField(max_length=200)
    url = models.URLField("URL")
    orden = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["orden", "id"]

    def __str__(self):
        return self.titulo


class RegistroAlcumus(models.Model):
    class Origen(models.TextChoices):
        ADMIN = "admin", "Panel de admin"
        AUTORREPORTE = "auto", "Autorreporte"
        DEMO = "demo", "Datos de demostración"

    integrante = models.ForeignKey(Integrante, on_delete=models.CASCADE, related_name="registros_alcumus")
    fecha = models.DateField()
    cantidad = models.PositiveSmallIntegerField(default=0)
    origen = models.CharField(max_length=10, choices=Origen.choices, default=Origen.ADMIN)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "registro de Alcumus"
        verbose_name_plural = "registros de Alcumus"
        ordering = ["-fecha"]
        constraints = [
            models.UniqueConstraint(fields=["integrante", "fecha"], name="alcumus_un_registro_por_dia"),
        ]

    def __str__(self):
        return f"{self.integrante} · {self.fecha}: {self.cantidad}"


class ProblemaExterno(models.Model):
    """Problema resuelto en un juez distinto a Codeforces (AtCoder, CSES, vJudge…).

    Lo reporta el integrante con su enlace personal (o un admin desde /panel/).
    Suma a sus conteos de resueltos en el día indicado (día de CDMX).
    """

    integrante = models.ForeignKey(Integrante, on_delete=models.CASCADE, related_name="externos")
    url = models.URLField("enlace al problema", max_length=500)
    juez = models.CharField(max_length=60, blank=True)
    fecha = models.DateField("día en que lo resolvió")
    recomendado = models.BooleanField("¿lo recomienda?", default=False)
    origen = models.CharField(
        max_length=10, choices=RegistroAlcumus.Origen.choices, default=RegistroAlcumus.Origen.AUTORREPORTE
    )
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "problema de otro juez"
        verbose_name_plural = "problemas de otros jueces"
        ordering = ["-fecha", "-creado"]
        constraints = [
            models.UniqueConstraint(
                fields=["integrante", "url"],
                name="problema_externo_unico",
                violation_error_message="Este integrante ya registró ese problema.",
            ),
        ]

    def __str__(self):
        return f"{self.integrante} · {self.etiqueta}"

    def save(self, *args, **kwargs):
        from .jueces import detectar_juez, normalizar_url

        self.url = normalizar_url(self.url)
        self.juez = detectar_juez(self.url)
        super().save(*args, **kwargs)

    @property
    def etiqueta(self) -> str:
        from .jueces import etiqueta_problema

        return etiqueta_problema(self.url)


class Recomendacion(models.Model):
    """Problema que un integrante recomienda al equipo, de cualquier juez (Codeforces incluido).

    No suma a los resueltos: solo aparece en "Problemas Recomendados" del panel público.
    """

    integrante = models.ForeignKey(Integrante, on_delete=models.CASCADE, related_name="recomendaciones")
    url = models.URLField("enlace al problema", max_length=500)
    juez = models.CharField(max_length=60, blank=True)
    comentario = models.CharField("¿por qué lo recomienda?", max_length=200, blank=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "recomendación"
        verbose_name_plural = "recomendaciones"
        ordering = ["-creado"]
        constraints = [
            models.UniqueConstraint(
                fields=["integrante", "url"],
                name="recomendacion_unica",
                violation_error_message="Este integrante ya recomendó ese problema.",
            ),
        ]

    def __str__(self):
        return f"{self.integrante} · {self.etiqueta}"

    def save(self, *args, **kwargs):
        from .jueces import detectar_juez, normalizar_url

        self.url = normalizar_url(self.url)
        self.juez = detectar_juez(self.url)
        super().save(*args, **kwargs)

    @property
    def etiqueta(self) -> str:
        from .jueces import etiqueta_problema

        return etiqueta_problema(self.url)
