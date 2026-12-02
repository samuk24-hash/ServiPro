from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Avg, Sum


class Usuario(AbstractUser):
    """Usuario único del sistema; el rol define qué puede hacer."""

    CLIENTE, TRABAJADOR, ADMIN = "CLIENTE", "TRABAJADOR", "ADMIN"
    ROLES = [(CLIENTE, "Cliente"), (TRABAJADOR, "Trabajador"), (ADMIN, "Administrador")]

    rol = models.CharField(max_length=12, choices=ROLES, default=CLIENTE)
    telefono = models.CharField("teléfono", max_length=20, blank=True)

    def save(self, *args, **kwargs):
        # Un superusuario creado con `createsuperuser` es la empresa.
        if self.is_superuser and self.rol != self.ADMIN:
            self.rol = self.ADMIN
        super().save(*args, **kwargs)

    @property
    def nombre_visible(self):
        return self.get_full_name() or self.username

    @property
    def es_cliente(self):
        return self.rol == self.CLIENTE

    @property
    def es_trabajador(self):
        return self.rol == self.TRABAJADOR

    @property
    def es_admin(self):
        return self.rol == self.ADMIN


class Servicio(models.Model):
    nombre = models.CharField(max_length=80, unique=True)
    descripcion = models.TextField()
    icono = models.CharField(max_length=40, default="bi-tools", help_text="Clase de Bootstrap Icons")
    precio_base = models.DecimalField("precio base", max_digits=10, decimal_places=2)
    activo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Trabajador(models.Model):
    PENDIENTE, APROBADO, RECHAZADO, SUSPENDIDO = "PENDIENTE", "APROBADO", "RECHAZADO", "SUSPENDIDO"
    ESTADOS = [
        (PENDIENTE, "Pendiente de aprobación"),
        (APROBADO, "Aprobado"),
        (RECHAZADO, "Rechazado"),
        (SUSPENDIDO, "Suspendido"),
    ]

    usuario = models.OneToOneField(Usuario, on_delete=models.CASCADE, related_name="perfil_trabajador")
    servicios = models.ManyToManyField(Servicio, related_name="trabajadores", verbose_name="servicios que ofrece")
    experiencia_anios = models.PositiveSmallIntegerField("años de experiencia", default=0)
    descripcion = models.TextField("presentación", blank=True)
    estado = models.CharField(max_length=12, choices=ESTADOS, default=PENDIENTE)
    disponible = models.BooleanField(default=True)
    creado = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creado"]
        verbose_name_plural = "trabajadores"

    def __str__(self):
        return self.usuario.nombre_visible

    # --- calificaciones ---
    def calificaciones_recibidas(self):
        return Calificacion.objects.filter(destinatario=self.usuario)

    def calificacion_promedio(self):
        prom = self.calificaciones_recibidas().aggregate(p=Avg("puntaje"))["p"]
        return round(prom, 2) if prom is not None else None

    def total_calificaciones(self):
        return self.calificaciones_recibidas().count()

    def ingresos_simulados(self):
        total = PagoSimulado.objects.filter(solicitud__trabajador=self).aggregate(t=Sum("monto_trabajador"))["t"]
        return total or 0

    @property
    def puede_recibir_trabajos(self):
        return self.estado == self.APROBADO and self.disponible


class Solicitud(models.Model):
    PENDIENTE, ASIGNADA, TERMINADA, PAGADA, CANCELADA = (
        "PENDIENTE", "ASIGNADA", "TERMINADA", "PAGADA", "CANCELADA",
    )
    ESTADOS = [
        (PENDIENTE, "Pendiente de asignación"),
        (ASIGNADA, "Asignada"),
        (TERMINADA, "Terminada por el trabajador"),
        (PAGADA, "Confirmada y pago liberado"),
        (CANCELADA, "Cancelada"),
    ]

    cliente = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="solicitudes")
    servicio = models.ForeignKey(Servicio, on_delete=models.PROTECT, related_name="solicitudes")
    trabajador = models.ForeignKey(
        Trabajador, null=True, blank=True, on_delete=models.SET_NULL, related_name="trabajos"
    )
    direccion = models.CharField("dirección", max_length=150)
    descripcion = models.TextField("descripción del problema")
    precio_acordado = models.DecimalField(max_digits=10, decimal_places=2)
    estado = models.CharField(max_length=12, choices=ESTADOS, default=PENDIENTE)
    creada = models.DateTimeField(auto_now_add=True)
    actualizada = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-creada"]
        verbose_name_plural = "solicitudes"

    def __str__(self):
        return f"#{self.pk} {self.servicio} — {self.cliente}"

    @property
    def activa(self):
        return self.estado in (self.PENDIENTE, self.ASIGNADA, self.TERMINADA)

    @property
    def cancelable(self):
        return self.estado in (self.PENDIENTE, self.ASIGNADA)


class PagoSimulado(models.Model):
    """Simula el cobro: no hay pasarela real (ver Sec. 4 de la plantilla)."""

    solicitud = models.OneToOneField(Solicitud, on_delete=models.CASCADE, related_name="pago")
    monto_total = models.DecimalField(max_digits=10, decimal_places=2)
    comision = models.DecimalField(max_digits=10, decimal_places=2)
    monto_trabajador = models.DecimalField(max_digits=10, decimal_places=2)
    fecha_liberacion = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-fecha_liberacion"]
        verbose_name = "pago simulado"
        verbose_name_plural = "pagos simulados"

    def __str__(self):
        return f"Pago solicitud #{self.solicitud_id}"


class Calificacion(models.Model):
    solicitud = models.ForeignKey(Solicitud, on_delete=models.CASCADE, related_name="calificaciones")
    autor = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="calificaciones_hechas")
    destinatario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="calificaciones_recibidas")
    puntaje = models.PositiveSmallIntegerField()  # 1 a 5
    comentario = models.CharField(max_length=200, blank=True)
    creada = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-creada"]
        verbose_name = "calificación"
        verbose_name_plural = "calificaciones"
        constraints = [
            models.UniqueConstraint(fields=["solicitud", "autor"], name="una_calificacion_por_autor"),
            models.CheckConstraint(
                condition=models.Q(puntaje__gte=1) & models.Q(puntaje__lte=5), name="puntaje_entre_1_y_5"
            ),
        ]

    def __str__(self):
        return f"{self.autor} → {self.destinatario}: {self.puntaje}"
