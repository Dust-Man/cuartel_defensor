from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path(
        "entrar/",
        auth_views.LoginView.as_view(template_name="llaneros/panel/login.html", redirect_authenticated_user=True),
        name="login",
    ),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("config/", views.config, name="config"),
    # Listas editables en línea (integrantes, reuniones, contests, recursos)
    path("lista/<slug:clave>/nuevo/", views.crud_crear, name="crud_crear"),
    path("lista/<slug:clave>/<int:pk>/", views.crud_fila, name="crud_fila"),
    path("lista/<slug:clave>/<int:pk>/editar/", views.crud_editar, name="crud_editar"),
    path("lista/<slug:clave>/<int:pk>/guardar/", views.crud_guardar, name="crud_guardar"),
    path("lista/<slug:clave>/<int:pk>/borrar/", views.crud_borrar, name="crud_borrar"),
    path("integrantes/<int:pk>/nuevo-token/", views.regenerar_token, name="regenerar_token"),
    # Tema de la semana
    path("tema/", views.tema, name="tema"),
    path("tema/nuevo/", views.tema_crear, name="tema_crear"),
    path("tema/<int:pk>/guardar/", views.tema_guardar, name="tema_guardar"),
    path("tema/<int:pk>/borrar/", views.tema_borrar, name="tema_borrar"),
    # Alcumus
    path("alcumus/", views.alcumus_semana, name="alcumus"),
    path("alcumus/<int:integrante_pk>/", views.alcumus_celda, name="alcumus_celda"),
    # Codeforces
    path("sync/", views.sync_estado, name="sync_estado"),
    path("sync/forzar/", views.sync_forzar, name="sync_forzar"),
]
