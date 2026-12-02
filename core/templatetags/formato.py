from decimal import Decimal

from django import template

register = template.Library()

CLASES_ESTADO = {
    # solicitudes
    "PENDIENTE": "warning",
    "ASIGNADA": "primary",
    "TERMINADA": "info",
    "PAGADA": "success",
    "CANCELADA": "secondary",
    # trabajadores
    "APROBADO": "success",
    "RECHAZADO": "danger",
    "SUSPENDIDO": "danger",
}


@register.filter
def cop(valor):
    """200000 -> $200.000 (pesos colombianos, sin decimales)."""
    try:
        numero = int(Decimal(valor).quantize(Decimal("1")))
    except Exception:
        return "—"
    return "$" + f"{numero:,}".replace(",", ".")


@register.filter
def clase_estado(estado):
    return CLASES_ESTADO.get(estado, "secondary")


@register.filter
def estrellas(valor):
    """4.3 -> ★★★★☆ (redondea al entero más cercano)."""
    if valor is None:
        return "Sin calificaciones"
    llenas = max(0, min(5, int(round(float(valor)))))
    return "★" * llenas + "☆" * (5 - llenas)


PASOS = {"PENDIENTE": 1, "ASIGNADA": 2, "TERMINADA": 3, "PAGADA": 4}


@register.filter
def paso(estado):
    """Posición de una solicitud en la línea de progreso (0 si fue cancelada)."""
    return PASOS.get(estado, 0)
