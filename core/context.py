from .models import Solicitud, Trabajador


def alertas_admin(request):
    """Contadores para la barra de navegación de la empresa."""
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and user.rol == "ADMIN":
        return {
            "alerta_trabajadores": Trabajador.objects.filter(estado=Trabajador.PENDIENTE).count(),
            "alerta_solicitudes": Solicitud.objects.filter(estado=Solicitud.PENDIENTE).count(),
        }
    return {}
