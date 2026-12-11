from django.urls import path

from . import views

urlpatterns = [
    path("", views.panel_publico, name="panel_publico"),
    path("health/", views.health, name="health"),
    path("temas/", views.temas, name="temas"),
    path("reportar/<str:token>/", views.reportar_alcumus, name="reportar_alcumus"),
    path("reportar/<str:token>/jueces/", views.reportar_jueces, name="reportar_jueces"),
    path("reportar/<str:token>/jueces/<int:pk>/quitar/", views.quitar_problema_externo, name="quitar_problema_externo"),
    path("reportar/<str:token>/recomendar/", views.recomendar_problema, name="recomendar_problema"),
    path("reportar/<str:token>/recomendar/<int:pk>/quitar/", views.quitar_recomendacion, name="quitar_recomendacion"),
    path("parciales/integrantes/", views.parcial_integrantes, name="parcial_integrantes"),
    path("parciales/carrera/", views.parcial_carrera, name="parcial_carrera"),
    path("parciales/contests/", views.parcial_contests, name="parcial_contests"),
    path("parciales/estado/", views.parcial_estado, name="parcial_estado"),
]
