from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Llaneros de la UAH · admin de respaldo"
admin.site.site_title = "Llaneros"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("panel/", include("llaneros.panel.urls")),
    path("", include("llaneros.urls")),
]
