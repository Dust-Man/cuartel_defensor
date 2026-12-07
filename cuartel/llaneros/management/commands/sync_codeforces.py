"""Descarga los datos de Codeforces y los guarda en la base de datos.

Pensado para cron, cada 10–15 minutos:

    */10 * * * *  cd /ruta/cuartel && /ruta/.venv/bin/python manage.py sync_codeforces
    30 4 * * *    cd /ruta/cuartel && /ruta/.venv/bin/python manage.py sync_codeforces --completo
"""

from django.core.management.base import BaseCommand, CommandError

from llaneros.codeforces.sincronizacion import sincronizar


class Command(BaseCommand):
    help = "Sincroniza ratings, envíos y contests de Codeforces."

    def add_arguments(self, parser):
        parser.add_argument(
            "--completo",
            action="store_true",
            help="Descarga todos los envíos (no solo los nuevos). Útil una vez al día.",
        )

    def handle(self, *args, **opciones):
        verboso = opciones["verbosity"] > 1
        resultado = sincronizar(
            completo=opciones["completo"],
            avisar=(lambda m: self.stdout.write(f"  {m}")) if verboso else None,
        )
        if resultado.omitida:
            self.stdout.write(self.style.WARNING("Ya hay una sincronización en curso; no se hizo nada."))
            return
        for aviso in resultado.avisos:
            self.stdout.write(self.style.WARNING(aviso))
        resumen = f"{resultado.nuevos_resueltos} problemas nuevos, {resultado.llamadas} llamadas a la API."
        if resultado.errores:
            for error in resultado.errores:
                self.stderr.write(self.style.ERROR(error))
            raise CommandError(f"Sincronización con errores ({resumen})")
        self.stdout.write(self.style.SUCCESS(f"Sincronización completa: {resumen}"))
