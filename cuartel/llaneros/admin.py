"""Django admin como respaldo del panel propio (/panel/)."""

from django.contrib import admin

from .models import (
    Configuracion,
    ContestCF,
    ContestManual,
    Integrante,
    ParticipacionContest,
    ProblemaExterno,
    ProblemaResuelto,
    Recomendacion,
    Recurso,
    RegistroAlcumus,
    Reunion,
    TemaSemana,
)


@admin.register(Configuracion)
class ConfiguracionAdmin(admin.ModelAdmin):
    list_display = ("objetivo", "ritmo_cf", "ritmo_alcumus", "meta_nombre", "meta_rating", "ultima_sync")
    readonly_fields = ("ultima_sync", "ultimo_intento_sync", "ultimo_error_sync", "sync_en_curso_desde")

    def has_add_permission(self, request):
        return not Configuracion.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Integrante)
class IntegranteAdmin(admin.ModelAdmin):
    list_display = ("nombre", "handle_cf", "usuario_alcumus", "activo", "orden", "rating", "rango", "handle_valido")
    list_editable = ("activo", "orden")
    list_filter = ("activo",)
    search_fields = ("nombre", "handle_cf", "usuario_alcumus")
    readonly_fields = ("token_reporte", "rating", "max_rating", "rango", "handle_valido", "info_actualizada", "ultimo_envio_id")


@admin.register(ProblemaResuelto)
class ProblemaResueltoAdmin(admin.ModelAdmin):
    list_display = ("integrante", "clave", "nombre", "rating_problema", "primer_ac")
    list_filter = ("integrante",)
    search_fields = ("clave", "nombre")
    date_hierarchy = "primer_ac"


@admin.register(ParticipacionContest)
class ParticipacionContestAdmin(admin.ModelAdmin):
    list_display = ("integrante", "contest_nombre", "lugar", "resueltos", "rating_antes", "rating_despues", "fecha")
    list_filter = ("integrante",)
    search_fields = ("contest_nombre",)


@admin.register(ContestCF)
class ContestCFAdmin(admin.ModelAdmin):
    list_display = ("nombre", "contest_id", "inicio")


@admin.register(ContestManual)
class ContestManualAdmin(admin.ModelAdmin):
    list_display = ("nombre", "plataforma", "inicio", "activo")
    list_editable = ("activo",)


@admin.register(Reunion)
class ReunionAdmin(admin.ModelAdmin):
    list_display = ("fecha_hora", "detalles", "enlace")


class RecursoInline(admin.TabularInline):
    model = Recurso
    extra = 1


@admin.register(TemaSemana)
class TemaSemanaAdmin(admin.ModelAdmin):
    list_display = ("nombre", "semana_inicio")
    inlines = [RecursoInline]


@admin.register(Recurso)
class RecursoAdmin(admin.ModelAdmin):
    list_display = ("titulo", "tema", "url", "orden")
    list_filter = ("tema",)


@admin.register(RegistroAlcumus)
class RegistroAlcumusAdmin(admin.ModelAdmin):
    list_display = ("integrante", "fecha", "cantidad", "origen", "actualizado")
    list_filter = ("integrante", "origen")
    date_hierarchy = "fecha"


@admin.register(ProblemaExterno)
class ProblemaExternoAdmin(admin.ModelAdmin):
    list_display = ("integrante", "juez", "url", "fecha", "recomendado", "origen", "creado")
    list_filter = ("integrante", "juez", "recomendado", "origen")
    search_fields = ("url", "juez")
    date_hierarchy = "fecha"
    readonly_fields = ("juez", "creado")


@admin.register(Recomendacion)
class RecomendacionAdmin(admin.ModelAdmin):
    list_display = ("integrante", "juez", "url", "comentario", "creado")
    list_filter = ("integrante", "juez")
    search_fields = ("url", "juez", "comentario")
    readonly_fields = ("juez", "creado")
