"""Marcadores de los datos de demostración (ver `seed_llaneros --demo`)."""

PREFIJO_DEMO = "demo:"
CONTEST_DEMO_ID = 990_001
CONTEST_FUTURO_DEMO_ID = 990_002


def limpiar_datos_demo() -> int:
    """Borra todo lo generado por `seed_llaneros --demo`. Devuelve cuántas filas borró."""
    from .models import ContestCF, ParticipacionContest, ProblemaExterno, ProblemaResuelto, RegistroAlcumus

    total = 0
    total += ProblemaResuelto.objects.filter(clave__startswith=PREFIJO_DEMO).delete()[0]
    total += ParticipacionContest.objects.filter(contest_id=CONTEST_DEMO_ID).delete()[0]
    total += ContestCF.objects.filter(contest_id=CONTEST_FUTURO_DEMO_ID).delete()[0]
    total += RegistroAlcumus.objects.filter(origen=RegistroAlcumus.Origen.DEMO).delete()[0]
    total += ProblemaExterno.objects.filter(origen=RegistroAlcumus.Origen.DEMO).delete()[0]
    return total
