"""Fechas en la zona de CDMX: días, semanas (inician en lunes) y meses."""

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.utils import timezone

CDMX = ZoneInfo("America/Mexico_City")
BOGOTA = ZoneInfo("America/Bogota")


def ahora() -> datetime:
    return timezone.now()


def hoy_cdmx(momento: datetime | None = None) -> date:
    return (momento or ahora()).astimezone(CDMX).date()


def fecha_cdmx(momento: datetime) -> date:
    """Día calendario (en CDMX) al que pertenece un instante."""
    return momento.astimezone(CDMX).date()


def inicio_del_dia(dia: date) -> datetime:
    """Medianoche de CDMX de `dia`, como datetime con zona."""
    return datetime.combine(dia, time.min, tzinfo=CDMX)


def lunes_de(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def primero_del_mes(dia: date) -> date:
    return dia.replace(day=1)


def desde_unix(segundos: int) -> datetime:
    return datetime.fromtimestamp(segundos, tz=ZoneInfo("UTC"))
