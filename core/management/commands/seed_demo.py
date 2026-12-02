"""
Carga los datos iniciales de ServiPro.

    python manage.py seed_demo            -> servicios + cuenta de la empresa
    python manage.py seed_demo --demo     -> además usuarios y solicitudes de ejemplo

Es seguro ejecutarlo varias veces: no duplica datos ni cambia contraseñas ya creadas.
"""
import os
from decimal import Decimal

from django.core.management.base import BaseCommand

from core import services
from core.models import Servicio, Solicitud, Trabajador, Usuario

SERVICIOS = [
    ("Plomería", "bi-droplet", "Reparación de fugas, grifería, sanitarios, tuberías y destapes.", 120000),
    ("Electricidad", "bi-lightning-charge", "Instalaciones, tomas, lámparas, tableros y corrección de fallas eléctricas.", 150000),
    ("Pintura", "bi-paint-bucket", "Pintura de interiores y fachadas, estuco y acabados.", 300000),
    ("Albañilería", "bi-bricks", "Muros, resanes, placas, ampliaciones y obra gris.", 450000),
    ("Carpintería", "bi-hammer", "Puertas, closets, cocinas integrales y muebles a medida.", 280000),
    ("Enchape y pisos", "bi-grid-3x3-gap", "Instalación de cerámica, porcelanato, laminados y guardaescobas.", 600000),
]

# usuario, nombres, apellidos, años, servicios, estado, presentación
TRABAJADORES = [
    ("plomero1", "Carlos", "Ramírez", 8, ["Plomería"], "APROBADO", "Plomero con 8 años de experiencia en reparaciones residenciales."),
    ("electricista1", "Andrea", "Gómez", 6, ["Electricidad"], "APROBADO", "Técnica electricista certificada, trabajo limpio y seguro."),
    ("pintor1", "Julián", "Herrera", 10, ["Pintura"], "APROBADO", "Pintor de interiores y fachadas, acabados de alta calidad."),
    ("albanil1", "Mauricio", "Díaz", 12, ["Albañilería", "Enchape y pisos"], "APROBADO", "Maestro de obra con experiencia en remodelaciones completas."),
    ("carpintero1", "Luis", "Orozco", 9, ["Carpintería"], "APROBADO", "Carpintero especializado en cocinas y closets a medida."),
    ("todero1", "Sandra", "Pineda", 5, ["Plomería", "Electricidad", "Pintura"], "APROBADO", "Mantenimiento integral del hogar: arreglos rápidos y confiables."),
    ("pendiente1", "Diego", "Valencia", 3, ["Plomería"], "PENDIENTE", "Plomero con 3 años de experiencia, busco más clientes."),
    ("pendiente2", "Marta", "Ocampo", 2, ["Pintura"], "PENDIENTE", "Pintora independiente, trabajo en apartamentos y casas."),
]


class Command(BaseCommand):
    help = "Carga servicios, la cuenta de la empresa y, con --demo, datos de ejemplo."

    def add_arguments(self, parser):
        parser.add_argument("--demo", action="store_true", help="Crea usuarios y solicitudes de ejemplo.")

    def handle(self, *args, **options):
        self._servicios()
        self._admin()
        demo = options["demo"] or os.environ.get("SEED_DEMO", "").lower() in ("1", "true", "yes")
        if demo:
            self._demo()

    # ------------------------------------------------------------------
    def _servicios(self):
        for nombre, icono, descripcion, precio in SERVICIOS:
            Servicio.objects.get_or_create(
                nombre=nombre,
                defaults={"icono": icono, "descripcion": descripcion, "precio_base": Decimal(precio)},
            )
        self.stdout.write(self.style.SUCCESS(f"Servicios listos ({Servicio.objects.count()})."))

    def _admin(self):
        username = os.environ.get("ADMIN_USERNAME", "admin")
        password = os.environ.get("ADMIN_PASSWORD", "")
        usuario, creado = Usuario.objects.get_or_create(
            username=username,
            defaults={"email": "admin@servipro.local", "first_name": "Empresa", "last_name": "ServiPro",
                      "rol": Usuario.ADMIN, "is_staff": True, "is_superuser": True},
        )
        if creado:
            usuario.set_password(password or "Admin12345!")
            usuario.save()
            if not password:
                self.stdout.write(self.style.WARNING(
                    f"Cuenta de la empresa creada: {username} / Admin12345!  → cambia esta contraseña "
                    "o define ADMIN_PASSWORD antes de publicar."))
            else:
                self.stdout.write(self.style.SUCCESS(f"Cuenta de la empresa creada: {username}."))
        else:
            self.stdout.write(f"Cuenta de la empresa ya existe: {username}.")

    def _demo(self):
        password = os.environ.get("DEMO_PASSWORD", "Demo12345!")
        cliente, creado = Usuario.objects.get_or_create(
            username="cliente1",
            defaults={"first_name": "Laura", "last_name": "Cardona", "email": "laura@example.com", "rol": Usuario.CLIENTE},
        )
        if creado:
            cliente.set_password(password)
            cliente.save()

        for username, nombre, apellido, anios, servicios, estado, texto in TRABAJADORES:
            usuario, creado = Usuario.objects.get_or_create(
                username=username,
                defaults={"first_name": nombre, "last_name": apellido, "email": f"{username}@example.com",
                          "rol": Usuario.TRABAJADOR},
            )
            if creado:
                usuario.set_password(password)
                usuario.save()
                perfil = Trabajador.objects.create(
                    usuario=usuario, experiencia_anios=anios, descripcion=texto,
                    estado=estado, disponible=estado == "APROBADO",
                )
                perfil.servicios.set(Servicio.objects.filter(nombre__in=servicios))

        # Solicitudes de ejemplo para que el panel no se vea vacío.
        if not Solicitud.objects.filter(cliente=cliente).exists():
            plomeria = Servicio.objects.get(nombre="Plomería")
            pintura = Servicio.objects.get(nombre="Pintura")
            electricidad = Servicio.objects.get(nombre="Electricidad")

            s1 = services.crear_solicitud(cliente, plomeria, "Cra 8 # 20-15, Pereira", "Fuga en el lavamanos del baño principal.")
            services.marcar_terminada(s1, s1.trabajador)
            services.confirmar_y_pagar(s1, 5, "Excelente servicio, muy puntual.")
            services.calificar_cliente(s1, 5, "Cliente amable.")

            services.crear_solicitud(cliente, pintura, "Av. Circunvalar # 5-30, Pereira", "Pintar sala y comedor (aprox. 40 m²).")
            services.crear_solicitud(cliente, electricidad, "Cra 8 # 20-15, Pereira", "Cambiar tomas y revisar el tablero eléctrico.")

        self.stdout.write(self.style.SUCCESS(
            f"Datos de demostración listos. Usuarios: cliente1, plomero1, pendiente1… (contraseña: {password})"))
