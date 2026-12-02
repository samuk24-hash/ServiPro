"""
Reglas de negocio de ServiPro (RN-01 a RN-07 de la guía).

Si cambias una regla, casi siempre es aquí. Las vistas solo llaman a estas
funciones y muestran el resultado.
"""
from decimal import Decimal

from django.conf import settings
from django.db import transaction

from .models import Calificacion, PagoSimulado, Solicitud, Trabajador


class ReglaNegocioError(Exception):
    """Se lanza cuando una acción no está permitida por las reglas del negocio."""


def _comision():
    return Decimal(settings.COMISION_PORCENTAJE) / Decimal(100)


# ---------------------------------------------------------------------------
# Asignación (RN-01, RN-02, RN-07)
# ---------------------------------------------------------------------------
def candidatos_para(solicitud):
    """Trabajadores aprobados y disponibles que ofrecen el servicio."""
    return Trabajador.objects.filter(
        estado=Trabajador.APROBADO, disponible=True, servicios=solicitud.servicio
    ).select_related("usuario")


def _clave_orden(trabajador):
    # RN-02: menos trabajos activos primero; en empate, mejor calificación.
    activos = trabajador.trabajos.filter(estado=Solicitud.ASIGNADA).count()
    return (activos, -(trabajador.calificacion_promedio() or 0))


@transaction.atomic
def asignar_trabajador(solicitud):
    """Asigna automáticamente al mejor candidato. Devuelve el trabajador o None."""
    if solicitud.estado != Solicitud.PENDIENTE:
        return None
    candidatos = list(candidatos_para(solicitud))
    if not candidatos:
        return None  # RN-07: queda PENDIENTE y se resalta en el panel de la empresa
    elegido = min(candidatos, key=_clave_orden)
    solicitud.trabajador = elegido
    solicitud.estado = Solicitud.ASIGNADA
    solicitud.save()
    return elegido


@transaction.atomic
def asignar_manual(solicitud, trabajador):
    """La empresa elige un trabajador concreto para una solicitud pendiente."""
    if solicitud.estado != Solicitud.PENDIENTE:
        raise ReglaNegocioError("Solo se pueden asignar solicitudes pendientes.")
    if not candidatos_para(solicitud).filter(pk=trabajador.pk).exists():
        raise ReglaNegocioError("Ese trabajador no está aprobado, disponible o no ofrece este servicio.")
    solicitud.trabajador = trabajador
    solicitud.estado = Solicitud.ASIGNADA
    solicitud.save()


def asignar_pendientes():
    """Reintenta asignar todas las solicitudes pendientes (más antiguas primero)."""
    asignadas = 0
    for solicitud in Solicitud.objects.filter(estado=Solicitud.PENDIENTE).order_by("creada"):
        if asignar_trabajador(solicitud):
            asignadas += 1
    return asignadas


# ---------------------------------------------------------------------------
# Ciclo de vida de la solicitud
# ---------------------------------------------------------------------------
def crear_solicitud(cliente, servicio, direccion, descripcion):
    solicitud = Solicitud.objects.create(
        cliente=cliente,
        servicio=servicio,
        direccion=direccion,
        descripcion=descripcion,
        precio_acordado=servicio.precio_base,
    )
    asignar_trabajador(solicitud)
    return solicitud


@transaction.atomic
def cancelar_solicitud(solicitud):
    if not solicitud.cancelable:
        raise ReglaNegocioError("Esta solicitud ya no se puede cancelar.")
    solicitud.estado = Solicitud.CANCELADA
    solicitud.save()


@transaction.atomic
def marcar_terminada(solicitud, trabajador):
    if solicitud.trabajador_id != trabajador.pk or solicitud.estado != Solicitud.ASIGNADA:
        raise ReglaNegocioError("Solo puedes terminar trabajos que tienes asignados.")
    solicitud.estado = Solicitud.TERMINADA
    solicitud.save()


# ---------------------------------------------------------------------------
# Pago simulado y calificaciones (RN-03 a RN-06)
# ---------------------------------------------------------------------------
def liberar_pago(solicitud):
    """RN-03 y RN-04: crea el pago simulado descontando la comisión."""
    total = solicitud.precio_acordado
    comision = (total * _comision()).quantize(Decimal("0.01"))
    pago = PagoSimulado.objects.create(
        solicitud=solicitud,
        monto_total=total,
        comision=comision,
        monto_trabajador=total - comision,
    )
    solicitud.estado = Solicitud.PAGADA
    solicitud.save()
    return pago


def _validar_puntaje(puntaje):
    if not isinstance(puntaje, int) or not 1 <= puntaje <= 5:
        raise ReglaNegocioError("El puntaje debe ser un número entre 1 y 5.")


def registrar_calificacion(solicitud, autor, puntaje, comentario=""):
    """RN-05 y RN-06: guarda la calificación y suspende si el promedio es bajo."""
    _validar_puntaje(puntaje)
    es_cliente = autor.pk == solicitud.cliente_id
    if not es_cliente and (solicitud.trabajador is None or autor.pk != solicitud.trabajador.usuario_id):
        raise ReglaNegocioError("No participas en esta solicitud.")
    if Calificacion.objects.filter(solicitud=solicitud, autor=autor).exists():
        raise ReglaNegocioError("Ya calificaste esta solicitud.")

    destinatario = solicitud.trabajador.usuario if es_cliente else solicitud.cliente
    Calificacion.objects.create(
        solicitud=solicitud, autor=autor, destinatario=destinatario,
        puntaje=puntaje, comentario=comentario,
    )
    if es_cliente:
        _evaluar_suspension(solicitud.trabajador)


def _evaluar_suspension(trabajador):
    """RN-06: promedio < umbral con un mínimo de calificaciones → SUSPENDIDO."""
    promedio = trabajador.calificacion_promedio()
    if (
        trabajador.estado == Trabajador.APROBADO
        and promedio is not None
        and trabajador.total_calificaciones() >= settings.MIN_CALIFICACIONES
        and promedio < settings.UMBRAL_CALIFICACION
    ):
        trabajador.estado = Trabajador.SUSPENDIDO
        trabajador.disponible = False
        trabajador.save()
        return True
    return False


@transaction.atomic
def confirmar_y_pagar(solicitud, puntaje, comentario=""):
    """El cliente confirma conformidad, califica (obligatorio) y se libera el pago."""
    if solicitud.estado != Solicitud.TERMINADA:
        raise ReglaNegocioError("El trabajador aún no marca este servicio como terminado.")
    registrar_calificacion(solicitud, solicitud.cliente, puntaje, comentario)
    return liberar_pago(solicitud)


@transaction.atomic
def calificar_cliente(solicitud, puntaje, comentario=""):
    """El trabajador califica al cliente una vez cerrado el servicio (RN-05)."""
    if solicitud.estado != Solicitud.PAGADA:
        raise ReglaNegocioError("Podrás calificar al cliente cuando confirme el servicio.")
    registrar_calificacion(solicitud, solicitud.trabajador.usuario, puntaje, comentario)


# ---------------------------------------------------------------------------
# Gestión de trabajadores por la empresa (RF-04)
# ---------------------------------------------------------------------------
TRANSICIONES = {
    "aprobar": (Trabajador.PENDIENTE, Trabajador.APROBADO),
    "rechazar": (Trabajador.PENDIENTE, Trabajador.RECHAZADO),
    "suspender": (Trabajador.APROBADO, Trabajador.SUSPENDIDO),
    "reactivar": (Trabajador.SUSPENDIDO, Trabajador.APROBADO),
    "reconsiderar": (Trabajador.RECHAZADO, Trabajador.APROBADO),
}


@transaction.atomic
def cambiar_estado_trabajador(trabajador, accion):
    if accion not in TRANSICIONES:
        raise ReglaNegocioError("Acción desconocida.")
    desde, hasta = TRANSICIONES[accion]
    if trabajador.estado != desde:
        raise ReglaNegocioError(f"No se puede {accion} a un trabajador en estado {trabajador.get_estado_display().lower()}.")
    trabajador.estado = hasta
    trabajador.disponible = hasta == Trabajador.APROBADO
    trabajador.save()
    if hasta == Trabajador.APROBADO:
        asignar_pendientes()  # ya hay un candidato nuevo para las solicitudes en espera
    return trabajador
