from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from . import services
from .models import Calificacion, PagoSimulado, Servicio, Solicitud, Trabajador, Usuario

admin.site.site_header = "ServiPro — Administración"
admin.site.site_title = "ServiPro"
admin.site.index_title = "Gestión de la plataforma"


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    list_display = ("username", "first_name", "last_name", "email", "rol", "is_active")
    list_filter = ("rol", "is_active")
    fieldsets = UserAdmin.fieldsets + (("ServiPro", {"fields": ("rol", "telefono")}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("ServiPro", {"fields": ("rol", "telefono")}),)


@admin.register(Servicio)
class ServicioAdmin(admin.ModelAdmin):
    list_display = ("nombre", "precio_base", "activo")
    list_editable = ("activo",)
    search_fields = ("nombre",)


@admin.register(Trabajador)
class TrabajadorAdmin(admin.ModelAdmin):
    list_display = ("usuario", "estado", "disponible", "experiencia_anios", "promedio")
    list_filter = ("estado", "disponible", "servicios")
    search_fields = ("usuario__username", "usuario__first_name", "usuario__last_name")
    filter_horizontal = ("servicios",)
    actions = ["aprobar_seleccionados", "suspender_seleccionados"]

    @admin.display(description="Calificación")
    def promedio(self, obj):
        return obj.calificacion_promedio() or "—"

    @admin.action(description="Aprobar trabajadores seleccionados (pendientes)")
    def aprobar_seleccionados(self, request, queryset):
        hechos = 0
        for t in queryset.filter(estado=Trabajador.PENDIENTE):
            services.cambiar_estado_trabajador(t, "aprobar")
            hechos += 1
        self.message_user(request, f"{hechos} trabajador(es) aprobado(s).")

    @admin.action(description="Suspender trabajadores seleccionados (aprobados)")
    def suspender_seleccionados(self, request, queryset):
        hechos = 0
        for t in queryset.filter(estado=Trabajador.APROBADO):
            services.cambiar_estado_trabajador(t, "suspender")
            hechos += 1
        self.message_user(request, f"{hechos} trabajador(es) suspendido(s).")


@admin.register(Solicitud)
class SolicitudAdmin(admin.ModelAdmin):
    list_display = ("id", "servicio", "cliente", "trabajador", "estado", "creada")
    list_filter = ("estado", "servicio")
    search_fields = ("cliente__username", "direccion")


@admin.register(PagoSimulado)
class PagoAdmin(admin.ModelAdmin):
    list_display = ("solicitud", "monto_total", "comision", "monto_trabajador", "fecha_liberacion")


@admin.register(Calificacion)
class CalificacionAdmin(admin.ModelAdmin):
    list_display = ("solicitud", "autor", "destinatario", "puntaje", "creada")
    list_filter = ("puntaje",)
