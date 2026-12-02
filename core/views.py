from django.contrib import messages
from django.db.models import Count, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.contrib.auth import login

from . import services
from .decorators import rol_requerido
from .forms import CalificacionForm, RegistroClienteForm, RegistroTrabajadorForm, SolicitudForm
from .models import Calificacion, PagoSimulado, Servicio, Solicitud, Trabajador, Usuario

CLIENTE, TRABAJADOR, ADMIN = Usuario.CLIENTE, Usuario.TRABAJADOR, Usuario.ADMIN


def _siguiente(request, por_defecto):
    """Devuelve el parámetro `next` solo si apunta a este mismo sitio."""
    destino = request.POST.get("next", "")
    if destino and url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return destino
    return por_defecto


def error_403(request, exception=None):
    return render(request, "403.html", status=403)


# ---------------------------------------------------------------------------
# Público y autenticación
# ---------------------------------------------------------------------------
def inicio(request):
    servicios = Servicio.objects.filter(activo=True)[:6]
    return render(request, "inicio.html", {"servicios": servicios})


def mi_panel(request):
    """Lleva a cada rol a su pantalla principal después de ingresar."""
    if not request.user.is_authenticated:
        return redirect("login")
    destino = {CLIENTE: "mis_solicitudes", TRABAJADOR: "mis_trabajos", ADMIN: "panel"}[request.user.rol]
    return redirect(destino)


def registro_cliente(request):
    if request.user.is_authenticated:
        return redirect("mi_panel")
    form = RegistroClienteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario)
        messages.success(request, "¡Bienvenido a ServiPro! Ya puedes solicitar tu primer servicio.")
        return redirect("catalogo")
    return render(request, "auth/registro.html", {
        "form": form, "titulo": "Crear cuenta de cliente",
        "subtitulo": "Contrata profesionales verificados con el respaldo de ServiPro.",
        "boton": "Crear mi cuenta",
    })


def registro_trabajador(request):
    if request.user.is_authenticated:
        return redirect("mi_panel")
    form = RegistroTrabajadorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        usuario = form.save()
        login(request, usuario)
        messages.success(request, "Registro recibido. La empresa revisará tu perfil y te avisará aquí cuando seas aprobado.")
        return redirect("mis_trabajos")
    return render(request, "auth/registro.html", {
        "form": form, "titulo": "Únete como profesional",
        "subtitulo": "Tu perfil será revisado por ServiPro antes de activarse en la plataforma.",
        "boton": "Enviar mi solicitud",
    })


# ---------------------------------------------------------------------------
# Cliente
# ---------------------------------------------------------------------------
@rol_requerido(CLIENTE)
def catalogo(request):
    return render(request, "cliente/catalogo.html", {"servicios": Servicio.objects.filter(activo=True)})


@rol_requerido(CLIENTE)
def solicitar(request, servicio_id):
    servicio = get_object_or_404(Servicio, pk=servicio_id, activo=True)
    form = SolicitudForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        solicitud = services.crear_solicitud(
            request.user, servicio, form.cleaned_data["direccion"], form.cleaned_data["descripcion"]
        )
        if solicitud.estado == Solicitud.ASIGNADA:
            messages.success(request, f"¡Listo! {solicitud.trabajador} atenderá tu servicio.")
        else:
            messages.info(request, "Recibimos tu solicitud. En cuanto haya un profesional disponible te lo asignaremos.")
        return redirect("solicitud_detalle", pk=solicitud.pk)
    return render(request, "cliente/solicitar.html", {"servicio": servicio, "form": form})


@rol_requerido(CLIENTE)
def mis_solicitudes(request):
    solicitudes = Solicitud.objects.filter(cliente=request.user).select_related("servicio", "trabajador__usuario")
    return render(request, "cliente/mis_solicitudes.html", {"solicitudes": solicitudes})


@rol_requerido(CLIENTE)
def solicitud_detalle(request, pk):
    solicitud = get_object_or_404(
        Solicitud.objects.select_related("servicio", "trabajador__usuario"), pk=pk, cliente=request.user
    )
    return render(request, "cliente/solicitud_detalle.html", {
        "s": solicitud,
        "pago": getattr(solicitud, "pago", None),
        "mi_calificacion": Calificacion.objects.filter(solicitud=solicitud, autor=request.user).first(),
    })


@require_POST
@rol_requerido(CLIENTE)
def solicitud_cancelar(request, pk):
    solicitud = get_object_or_404(Solicitud, pk=pk, cliente=request.user)
    try:
        services.cancelar_solicitud(solicitud)
        messages.success(request, "Solicitud cancelada.")
    except services.ReglaNegocioError as e:
        messages.error(request, str(e))
    return redirect("solicitud_detalle", pk=pk)


@rol_requerido(CLIENTE)
def solicitud_confirmar(request, pk):
    solicitud = get_object_or_404(Solicitud.objects.select_related("trabajador__usuario", "servicio"), pk=pk, cliente=request.user)
    if solicitud.estado != Solicitud.TERMINADA:
        messages.error(request, "Este servicio aún no está listo para confirmar.")
        return redirect("solicitud_detalle", pk=pk)
    form = CalificacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.confirmar_y_pagar(solicitud, form.cleaned_data["puntaje"], form.cleaned_data["comentario"])
            messages.success(request, "¡Gracias! Confirmaste el servicio y el pago fue liberado al profesional.")
            return redirect("solicitud_detalle", pk=pk)
        except services.ReglaNegocioError as e:
            messages.error(request, str(e))
    return render(request, "partials/calificar.html", {
        "form": form, "solicitud": solicitud,
        "titulo": "Confirmar servicio y calificar",
        "pregunta": f"¿Cómo estuvo el trabajo de {solicitud.trabajador}?",
        "boton": "Confirmar y liberar pago",
        "aviso_monto": solicitud.precio_acordado,
        "volver": "solicitud_detalle",
    })


# ---------------------------------------------------------------------------
# Trabajador
# ---------------------------------------------------------------------------
def _perfil(request):
    return get_object_or_404(Trabajador.objects.select_related("usuario"), usuario=request.user)


@rol_requerido(TRABAJADOR)
def mis_trabajos(request):
    perfil = _perfil(request)
    trabajos = perfil.trabajos.select_related("servicio", "cliente")
    calificados = set(
        Calificacion.objects.filter(autor=request.user, solicitud__in=trabajos).values_list("solicitud_id", flat=True)
    )
    return render(request, "trabajador/mis_trabajos.html", {
        "perfil": perfil,
        "activos": [t for t in trabajos if t.estado == Solicitud.ASIGNADA],
        "por_confirmar": [t for t in trabajos if t.estado == Solicitud.TERMINADA],
        "cerrados": [t for t in trabajos if t.estado == Solicitud.PAGADA],
        "calificados": calificados,
    })


@require_POST
@rol_requerido(TRABAJADOR)
def trabajo_terminar(request, pk):
    perfil = _perfil(request)
    solicitud = get_object_or_404(Solicitud, pk=pk, trabajador=perfil)
    try:
        services.marcar_terminada(solicitud, perfil)
        messages.success(request, "Trabajo marcado como terminado. Esperando la confirmación del cliente.")
    except services.ReglaNegocioError as e:
        messages.error(request, str(e))
    return redirect("mis_trabajos")


@rol_requerido(TRABAJADOR)
def trabajo_calificar(request, pk):
    perfil = _perfil(request)
    solicitud = get_object_or_404(Solicitud.objects.select_related("cliente", "servicio"), pk=pk, trabajador=perfil)
    if solicitud.estado != Solicitud.PAGADA or Calificacion.objects.filter(solicitud=solicitud, autor=request.user).exists():
        messages.error(request, "No hay nada pendiente por calificar en este trabajo.")
        return redirect("mis_trabajos")
    form = CalificacionForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            services.calificar_cliente(solicitud, form.cleaned_data["puntaje"], form.cleaned_data["comentario"])
            messages.success(request, "Gracias por calificar al cliente.")
            return redirect("mis_trabajos")
        except services.ReglaNegocioError as e:
            messages.error(request, str(e))
    return render(request, "partials/calificar.html", {
        "form": form, "solicitud": solicitud,
        "titulo": "Calificar al cliente",
        "pregunta": f"¿Cómo fue trabajar con {solicitud.cliente.nombre_visible}?",
        "boton": "Enviar calificación",
        "volver": "mis_trabajos",
    })


@rol_requerido(TRABAJADOR)
def perfil_trabajador(request):
    perfil = _perfil(request)
    if request.method == "POST":
        if perfil.estado == Trabajador.APROBADO:
            perfil.disponible = not perfil.disponible
            perfil.save(update_fields=["disponible"])
            if perfil.disponible:
                services.asignar_pendientes()
            messages.success(request, "Ahora estás disponible." if perfil.disponible else "Quedaste como no disponible.")
        else:
            messages.error(request, "Solo los trabajadores aprobados pueden cambiar su disponibilidad.")
        return redirect("perfil_trabajador")
    return render(request, "trabajador/perfil.html", {
        "perfil": perfil,
        "recibidas": perfil.calificaciones_recibidas().select_related("autor")[:10],
        "trabajos_pagados": perfil.trabajos.filter(estado=Solicitud.PAGADA).count(),
    })


# ---------------------------------------------------------------------------
# Empresa (administrador)
# ---------------------------------------------------------------------------
@rol_requerido(ADMIN)
def panel(request):
    por_estado = dict(Solicitud.objects.values_list("estado").annotate(n=Count("id")))
    pagos = PagoSimulado.objects.aggregate(total=Sum("monto_total"), comision=Sum("comision"), trabajadores=Sum("monto_trabajador"))
    return render(request, "panel/panel.html", {
        "resumen": [(codigo, etiqueta, por_estado.get(codigo, 0)) for codigo, etiqueta in Solicitud.ESTADOS],
        "total_solicitudes": sum(por_estado.values()),
        "trabajadores_pendientes": Trabajador.objects.filter(estado=Trabajador.PENDIENTE).select_related("usuario"),
        "solicitudes_pendientes": Solicitud.objects.filter(estado=Solicitud.PENDIENTE).select_related("servicio", "cliente"),
        "n_aprobados": Trabajador.objects.filter(estado=Trabajador.APROBADO).count(),
        "n_suspendidos": Trabajador.objects.filter(estado=Trabajador.SUSPENDIDO).count(),
        "pagos": pagos,
        "ultimas": Solicitud.objects.select_related("servicio", "cliente", "trabajador__usuario")[:6],
    })


@rol_requerido(ADMIN)
def panel_trabajadores(request):
    estado = request.GET.get("estado", "")
    trabajadores = Trabajador.objects.select_related("usuario").prefetch_related("servicios")
    if estado in dict(Trabajador.ESTADOS):
        trabajadores = trabajadores.filter(estado=estado)
    return render(request, "panel/trabajadores.html", {
        "trabajadores": trabajadores, "estado": estado, "estados": Trabajador.ESTADOS,
    })


@require_POST
@rol_requerido(ADMIN)
def panel_trabajador_accion(request, pk, accion):
    trabajador = get_object_or_404(Trabajador, pk=pk)
    try:
        services.cambiar_estado_trabajador(trabajador, accion)
        messages.success(request, f"{trabajador}: {trabajador.get_estado_display().lower()}.")
    except services.ReglaNegocioError as e:
        messages.error(request, str(e))
    return redirect(_siguiente(request, "panel_trabajadores"))


@rol_requerido(ADMIN)
def panel_solicitudes(request):
    estado = request.GET.get("estado", "")
    solicitudes = Solicitud.objects.select_related("servicio", "cliente", "trabajador__usuario")
    if estado in dict(Solicitud.ESTADOS):
        solicitudes = solicitudes.filter(estado=estado)
    solicitudes = list(solicitudes)
    for s in solicitudes:
        if s.estado == Solicitud.PENDIENTE:
            s.candidatos = services.candidatos_para(s)
    return render(request, "panel/solicitudes.html", {
        "solicitudes": solicitudes, "estado": estado, "estados": Solicitud.ESTADOS,
    })


@require_POST
@rol_requerido(ADMIN)
def panel_solicitud_asignar(request, pk):
    solicitud = get_object_or_404(Solicitud, pk=pk)
    trabajador_id = request.POST.get("trabajador")
    try:
        if trabajador_id:
            services.asignar_manual(solicitud, get_object_or_404(Trabajador, pk=trabajador_id))
            messages.success(request, f"Solicitud #{pk} asignada manualmente.")
        elif services.asignar_trabajador(solicitud):
            messages.success(request, f"Solicitud #{pk} asignada automáticamente.")
        else:
            messages.warning(request, "Todavía no hay trabajadores disponibles para este servicio.")
    except services.ReglaNegocioError as e:
        messages.error(request, str(e))
    return redirect(_siguiente(request, "panel_solicitudes"))


@rol_requerido(ADMIN)
def panel_pagos(request):
    pagos = PagoSimulado.objects.select_related("solicitud__servicio", "solicitud__cliente", "solicitud__trabajador__usuario")
    totales = pagos.aggregate(total=Sum("monto_total"), comision=Sum("comision"), trabajadores=Sum("monto_trabajador"))
    return render(request, "panel/pagos.html", {"pagos": pagos, "totales": totales})
