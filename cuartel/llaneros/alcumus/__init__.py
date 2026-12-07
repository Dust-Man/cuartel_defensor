"""Integración con Alcumus (AoPS).

Alcumus no tiene API pública y no hacemos scraping con credenciales, así que
la única fuente es el registro manual (panel de admin o autorreporte con token).

Todo el resto del código pide los datos a través de `fuente()`. Si algún día
existe una fuente automática, basta con implementar otra clase con la misma
interfaz y devolverla aquí.
"""

from datetime import date
from typing import Protocol

from django.db.models import Sum


class FuenteAlcumus(Protocol):
    def total(self, integrante, desde: date, hasta: date) -> int:
        """Problemas hechos entre `desde` y `hasta` (ambos inclusive, días CDMX)."""

    def registrar(self, integrante, dia: date, cantidad: int, origen: str) -> None:
        """Guarda la cantidad de un día (reemplaza el valor anterior)."""

    def borrar(self, integrante, dia: date) -> None:
        """Quita el registro de un día."""


class FuenteManual:
    def total(self, integrante, desde: date, hasta: date) -> int:
        from llaneros.models import RegistroAlcumus

        resultado = RegistroAlcumus.objects.filter(
            integrante=integrante, fecha__gte=desde, fecha__lte=hasta
        ).aggregate(t=Sum("cantidad"))
        return resultado["t"] or 0

    def registrar(self, integrante, dia: date, cantidad: int, origen: str) -> None:
        from llaneros.models import RegistroAlcumus

        RegistroAlcumus.objects.update_or_create(
            integrante=integrante, fecha=dia, defaults={"cantidad": cantidad, "origen": origen}
        )

    def borrar(self, integrante, dia: date) -> None:
        from llaneros.models import RegistroAlcumus

        RegistroAlcumus.objects.filter(integrante=integrante, fecha=dia).delete()


_fuente: FuenteAlcumus = FuenteManual()


def fuente() -> FuenteAlcumus:
    return _fuente
