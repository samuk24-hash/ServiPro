from django.contrib.auth import views as auth_views
from django.urls import path

from . import views
from .forms import LoginForm

urlpatterns = [
    # Público
    path("", views.inicio, name="inicio"),
    path("ingresar/", auth_views.LoginView.as_view(
        template_name="auth/login.html", authentication_form=LoginForm, redirect_authenticated_user=True,
    ), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("registro/cliente/", views.registro_cliente, name="registro_cliente"),
    path("registro/trabajador/", views.registro_trabajador, name="registro_trabajador"),
    path("mi-panel/", views.mi_panel, name="mi_panel"),

    # Cliente
    path("catalogo/", views.catalogo, name="catalogo"),
    path("solicitar/<int:servicio_id>/", views.solicitar, name="solicitar"),
    path("mis-solicitudes/", views.mis_solicitudes, name="mis_solicitudes"),
    path("solicitud/<int:pk>/", views.solicitud_detalle, name="solicitud_detalle"),
    path("solicitud/<int:pk>/cancelar/", views.solicitud_cancelar, name="solicitud_cancelar"),
    path("solicitud/<int:pk>/confirmar/", views.solicitud_confirmar, name="solicitud_confirmar"),

    # Trabajador
    path("mis-trabajos/", views.mis_trabajos, name="mis_trabajos"),
    path("trabajo/<int:pk>/terminar/", views.trabajo_terminar, name="trabajo_terminar"),
    path("trabajo/<int:pk>/calificar/", views.trabajo_calificar, name="trabajo_calificar"),
    path("perfil/", views.perfil_trabajador, name="perfil_trabajador"),

    # Empresa (administrador)
    path("panel/", views.panel, name="panel"),
    path("panel/trabajadores/", views.panel_trabajadores, name="panel_trabajadores"),
    path("panel/trabajadores/<int:pk>/<str:accion>/", views.panel_trabajador_accion, name="panel_trabajador_accion"),
    path("panel/solicitudes/", views.panel_solicitudes, name="panel_solicitudes"),
    path("panel/solicitudes/<int:pk>/asignar/", views.panel_solicitud_asignar, name="panel_solicitud_asignar"),
    path("panel/pagos/", views.panel_pagos, name="panel_pagos"),
]
