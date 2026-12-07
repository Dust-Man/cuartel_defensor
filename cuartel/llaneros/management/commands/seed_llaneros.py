"""Datos semilla: configuración, los 3 integrantes, tema, reunión y (opcional) datos demo.

    python manage.py seed_llaneros            # solo datos base (idempotente)
    python manage.py seed_llaneros --demo     # además, envíos/ratings/Alcumus inventados
    python manage.py seed_llaneros --limpiar-demo
"""

import random
from datetime import datetime, time, timedelta

from django.core.management.base import BaseCommand
from django.db import transaction

from llaneros.demo import CONTEST_DEMO_ID, CONTEST_FUTURO_DEMO_ID, PREFIJO_DEMO, limpiar_datos_demo
from llaneros.fechas import CDMX, ahora, hoy_cdmx, lunes_de
from llaneros.models import (
    Configuracion,
    ContestCF,
    Integrante,
    ParticipacionContest,
    ProblemaExterno,
    ProblemaResuelto,
    Recurso,
    RegistroAlcumus,
    Reunion,
    TemaSemana,
)

# Handles de ejemplo: reemplázalos desde /panel/ o /admin/.
INTEGRANTES = [
    ("Daniel", "handle_daniel"),
    ("Diego", "handle_diego"),
    ("Carlos", "carlosgaelhp"),
]

RECURSOS_BINARY_SEARCH = [
    ("CP-Algorithms: Binary Search", "https://cp-algorithms.com/num_methods/binary_search.html"),
    ("USACO Guide: Binary Search", "https://usaco.guide/silver/binary-search"),
    ("Codeforces EDU: Binary Search", "https://codeforces.com/edu/course/2/lesson/6"),
]


class Command(BaseCommand):
    help = "Carga los datos semilla del Centro de Entrenamiento (y datos demo con --demo)."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Genera estadísticas inventadas para probar.")
        parser.add_argument("--limpiar-demo", action="store_true", help="Borra los datos demo.")

    @transaction.atomic
    def handle(self, *args, **opciones):
        if opciones["limpiar_demo"]:
            self.limpiar_demo()
            return

        Configuracion.obtener()
        for orden, (nombre, handle) in enumerate(INTEGRANTES):
            Integrante.objects.get_or_create(nombre=nombre, defaults={"handle_cf": handle, "orden": orden})

        lunes = lunes_de(hoy_cdmx())
        tema, creado = TemaSemana.objects.get_or_create(semana_inicio=lunes, defaults={"nombre": "Binary Search"})
        if creado:
            for orden, (titulo, url) in enumerate(RECURSOS_BINARY_SEARCH):
                Recurso.objects.create(tema=tema, titulo=titulo, url=url, orden=orden)

        if not Reunion.objects.filter(fecha_hora__gte=ahora()).exists():
            sabado = lunes + timedelta(days=5)
            if sabado < hoy_cdmx():
                sabado += timedelta(days=7)
            Reunion.objects.create(
                fecha_hora=datetime.combine(sabado, time(11, 0), tzinfo=CDMX),
                detalles="Repaso de Binary Search y upsolving del último contest.",
                enlace="https://meet.google.com/",
            )

        self.stdout.write(self.style.SUCCESS("Datos base listos."))
        if opciones["demo"]:
            self.cargar_demo()

    def cargar_demo(self):
        self.limpiar_demo(silencioso=True)
        rng = random.Random(2027)
        hoy = hoy_cdmx()
        momento = ahora()
        perfiles = {"Daniel": (1010, 3.4), "Diego": (1135, 2.6), "Carlos": (700, 3.1)}

        for integrante in Integrante.objects.activos():
            rating, ritmo = perfiles.get(integrante.nombre, (900, 2.5))
            integrante.rating = rating
            integrante.max_rating = rating + 40
            integrante.save(update_fields=["rating", "max_rating"])

            n = 0
            for dias_atras in range(45, -1, -1):
                dia = hoy - timedelta(days=dias_atras)
                cantidad = max(0, round(rng.gauss(ritmo, 1.6)))
                for _ in range(cantidad):
                    hora = time(rng.randint(8, 23), rng.randint(0, 59))
                    instante = datetime.combine(dia, hora, tzinfo=CDMX)
                    if instante > momento:
                        instante = momento - timedelta(minutes=rng.randint(1, 60))
                    n += 1
                    ProblemaResuelto.objects.create(
                        integrante=integrante,
                        clave=f"{PREFIJO_DEMO}{n}",
                        nombre=f"Problema demo {n}",
                        rating_problema=rng.choice([800, 900, 1000, 1100, 1200]),
                        primer_ac=instante,
                    )
                RegistroAlcumus.objects.create(
                    integrante=integrante,
                    fecha=dia,
                    cantidad=max(0, round(rng.gauss(5, 2))),
                    origen=RegistroAlcumus.Origen.DEMO,
                )

            if integrante.nombre != "Diego":  # alguien que "no participó"
                cambio = rng.randint(-35, 60)
                ParticipacionContest.objects.create(
                    integrante=integrante,
                    contest_id=CONTEST_DEMO_ID,
                    contest_nombre="Codeforces Round (Div. 3) · demo",
                    lugar=rng.randint(1500, 9000),
                    resueltos=rng.randint(2, 5),
                    rating_antes=rating - cambio,
                    rating_despues=rating,
                    fecha=momento - timedelta(days=3),
                )

        externos = [
            ("Daniel", "https://atcoder.jp/contests/abc300/tasks/abc300_c", 1, True),
            ("Carlos", "https://cses.fi/problemset/task/1068", 0, True),
            ("Diego", "https://cses.fi/problemset/task/1083", 2, False),
            ("Carlos", "https://omegaup.com/arena/problem/Suma-de-dos", 4, True),
        ]
        for nombre, url, dias_atras, recomendado in externos:
            integrante = Integrante.objects.filter(nombre=nombre).first()
            if integrante:
                ProblemaExterno.objects.create(
                    integrante=integrante, url=url, fecha=hoy - timedelta(days=dias_atras),
                    recomendado=recomendado, origen=RegistroAlcumus.Origen.DEMO,
                )

        ContestCF.objects.update_or_create(
            contest_id=CONTEST_FUTURO_DEMO_ID,
            defaults={
                "nombre": "Codeforces Round (Div. 3) · demo",
                "inicio": momento + timedelta(days=2, hours=3),
                "duracion_segundos": 2 * 3600 + 15 * 60,
            },
        )
        self.stdout.write(self.style.SUCCESS("Datos demo generados."))

    def limpiar_demo(self, silencioso=False):
        limpiar_datos_demo()
        if not silencioso:
            self.stdout.write(self.style.SUCCESS("Datos demo borrados."))
