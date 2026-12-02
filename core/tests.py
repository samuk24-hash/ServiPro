"""
Pruebas automáticas de ServiPro.

Cada prueba indica entre paréntesis el caso de la guía (CP-xx) o el requisito (RF-xx)
que verifica, para usarlas como evidencia en la Sec. 9 y la Sec. 14 de la plantilla.

    python manage.py test
"""
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse

from . import services
from .models import Calificacion, PagoSimulado, Servicio, Solicitud, Trabajador, Usuario


def crear_trabajador(username, servicio, estado="APROBADO", disponible=True):
    usuario = Usuario.objects.create_user(username, password="Clave12345!", rol=Usuario.TRABAJADOR,
                                          first_name=username.capitalize(), last_name="Prueba")
    perfil = Trabajador.objects.create(usuario=usuario, estado=estado, disponible=disponible, experiencia_anios=3)
    perfil.servicios.add(servicio)
    return perfil


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class BaseTest(TestCase):
    def setUp(self):
        self.plomeria = Servicio.objects.create(nombre="Plomería", descripcion="x", precio_base=Decimal("200000"))
        self.pintura = Servicio.objects.create(nombre="Pintura", descripcion="x", precio_base=Decimal("300000"))
        self.cliente = Usuario.objects.create_user("cliente", password="Clave12345!", rol=Usuario.CLIENTE,
                                                   first_name="Ana", last_name="Cliente")
        self.admin = Usuario.objects.create_superuser("empresa", password="Clave12345!")
        self.w = crear_trabajador("carlos", self.plomeria)

    def nueva_solicitud(self, servicio=None):
        return services.crear_solicitud(self.cliente, servicio or self.plomeria, "Calle 1", "Arreglar fuga")


class ReglasDeNegocio(BaseTest):
    def test_superusuario_es_admin(self):
        self.assertEqual(self.admin.rol, Usuario.ADMIN)

    def test_asigna_trabajador_aprobado_cp05(self):
        """CP-05 / RF-07: con un trabajador disponible la solicitud queda ASIGNADA."""
        s = self.nueva_solicitud()
        self.assertEqual(s.estado, Solicitud.ASIGNADA)
        self.assertEqual(s.trabajador, self.w)

    def test_sin_candidatos_queda_pendiente_cp06(self):
        """CP-06 / RN-07: sin candidatos queda PENDIENTE."""
        s = self.nueva_solicitud(self.pintura)
        self.assertEqual(s.estado, Solicitud.PENDIENTE)
        self.assertIsNone(s.trabajador)

    def test_trabajador_pendiente_no_se_asigna_rn01(self):
        """RN-01: un trabajador PENDIENTE, RECHAZADO o SUSPENDIDO no recibe trabajos."""
        for estado in ("PENDIENTE", "RECHAZADO", "SUSPENDIDO"):
            self.w.estado = estado
            self.w.save()
            self.assertEqual(self.nueva_solicitud().estado, Solicitud.PENDIENTE, estado)

    def test_no_disponible_no_se_asigna(self):
        self.w.disponible = False
        self.w.save()
        self.assertEqual(self.nueva_solicitud().estado, Solicitud.PENDIENTE)

    def test_prefiere_menos_trabajos_activos_rn02(self):
        """RN-02: gana el trabajador con menos trabajos activos."""
        otro = crear_trabajador("maria", self.plomeria)
        primera = self.nueva_solicitud()
        segunda = self.nueva_solicitud()
        self.assertNotEqual(primera.trabajador, segunda.trabajador)
        self.assertEqual({primera.trabajador, segunda.trabajador}, {self.w, otro})

    def test_aprobar_trabajador_asigna_pendientes(self):
        """Al aprobar a alguien, las solicitudes en espera se asignan solas."""
        self.w.estado = "PENDIENTE"
        self.w.save()
        s = self.nueva_solicitud()
        self.assertEqual(s.estado, Solicitud.PENDIENTE)
        services.cambiar_estado_trabajador(self.w, "aprobar")
        s.refresh_from_db()
        self.assertEqual(s.estado, Solicitud.ASIGNADA)

    def test_flujo_completo_y_comision_cp07_cp08(self):
        """CP-07 y CP-08 / RF-10, RF-11: $200.000 → comisión $30.000, profesional $170.000."""
        s = self.nueva_solicitud()
        services.marcar_terminada(s, self.w)
        pago = services.confirmar_y_pagar(s, 5, "Muy bien")
        s.refresh_from_db()
        self.assertEqual(s.estado, Solicitud.PAGADA)
        self.assertEqual(pago.comision, Decimal("30000.00"))
        self.assertEqual(pago.monto_trabajador, Decimal("170000.00"))
        self.assertEqual(PagoSimulado.objects.count(), 1)

    def test_no_se_puede_pagar_sin_terminar(self):
        s = self.nueva_solicitud()
        with self.assertRaises(services.ReglaNegocioError):
            services.confirmar_y_pagar(s, 5)

    def test_calificacion_obligatoria_y_valida_cp09(self):
        """CP-09 / RF-12: el puntaje debe estar entre 1 y 5; sin calificar no hay pago."""
        s = self.nueva_solicitud()
        services.marcar_terminada(s, self.w)
        for malo in (0, 6, -1):
            with self.assertRaises(services.ReglaNegocioError):
                services.confirmar_y_pagar(s, malo)
        s.refresh_from_db()
        self.assertEqual(s.estado, Solicitud.TERMINADA)
        self.assertFalse(PagoSimulado.objects.exists())

    def test_trabajador_califica_cliente_despues_del_pago(self):
        s = self.nueva_solicitud()
        with self.assertRaises(services.ReglaNegocioError):
            services.calificar_cliente(s, 5)
        services.marcar_terminada(s, self.w)
        services.confirmar_y_pagar(s, 4)
        services.calificar_cliente(s, 5, "Buen cliente")
        self.assertEqual(Calificacion.objects.filter(destinatario=self.cliente).count(), 1)
        with self.assertRaises(services.ReglaNegocioError):  # no se puede calificar dos veces
            services.calificar_cliente(s, 5)

    def test_suspension_automatica_cp10(self):
        """CP-10 / RF-13 / RN-06: 3 calificaciones con promedio < 4 → SUSPENDIDO."""
        for i in range(3):
            s = self.nueva_solicitud()
            services.marcar_terminada(s, self.w)
            services.confirmar_y_pagar(s, 3)
            self.w.refresh_from_db()
            esperado = "SUSPENDIDO" if i == 2 else "APROBADO"
            self.assertEqual(self.w.estado, esperado, f"tras la calificación {i + 1}")
        self.assertFalse(self.w.disponible)
        self.assertEqual(self.nueva_solicitud().estado, Solicitud.PENDIENTE)

    def test_buen_promedio_no_suspende(self):
        for puntaje in (5, 4, 4):
            s = self.nueva_solicitud()
            services.marcar_terminada(s, self.w)
            services.confirmar_y_pagar(s, puntaje)
        self.w.refresh_from_db()
        self.assertEqual(self.w.estado, "APROBADO")

    def test_cancelar(self):
        s = self.nueva_solicitud()
        services.cancelar_solicitud(s)
        self.assertEqual(s.estado, Solicitud.CANCELADA)
        with self.assertRaises(services.ReglaNegocioError):
            services.cancelar_solicitud(s)

    def test_asignacion_manual(self):
        s = self.nueva_solicitud(self.pintura)
        pintor = crear_trabajador("pintor", self.pintura)
        # el pintor ya estaba aprobado al crear la solicitud? No: la solicitud quedó pendiente antes.
        services.asignar_manual(s, pintor)
        self.assertEqual(s.estado, Solicitud.ASIGNADA)
        with self.assertRaises(services.ReglaNegocioError):
            services.asignar_manual(s, pintor)


class Vistas(BaseTest):
    def entrar(self, usuario):
        self.client.force_login(usuario)

    def test_paginas_publicas(self):
        for nombre in ("inicio", "login", "registro_cliente", "registro_trabajador"):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 200, nombre)

    def test_registro_cliente_cp01(self):
        """CP-01 / RF-01: registro válido crea la cuenta y redirige al catálogo."""
        r = self.client.post(reverse("registro_cliente"), {
            "username": "nuevo", "first_name": "Nuevo", "last_name": "Cliente", "email": "n@x.co",
            "telefono": "3001234567", "password1": "ClaveSegura#2026", "password2": "ClaveSegura#2026",
        })
        self.assertRedirects(r, reverse("catalogo"))
        self.assertEqual(Usuario.objects.get(username="nuevo").rol, Usuario.CLIENTE)

    def test_registro_trabajador_queda_pendiente_cp02(self):
        """CP-02 / RF-02, RF-03: el trabajador queda PENDIENTE y no recibe trabajos."""
        r = self.client.post(reverse("registro_trabajador"), {
            "username": "plomero2", "first_name": "Pedro", "last_name": "Plomero", "email": "p@x.co",
            "telefono": "3000000000", "password1": "ClaveSegura#2026", "password2": "ClaveSegura#2026",
            "servicios": [self.plomeria.pk], "experiencia_anios": 4, "descripcion": "Plomero con experiencia.",
        })
        self.assertRedirects(r, reverse("mis_trabajos"))
        perfil = Trabajador.objects.get(usuario__username="plomero2")
        self.assertEqual(perfil.estado, "PENDIENTE")
        self.assertNotIn(perfil, services.candidatos_para(self.nueva_solicitud()))

    def test_registro_trabajador_exige_servicio(self):
        r = self.client.post(reverse("registro_trabajador"), {
            "username": "sinservicio", "first_name": "A", "last_name": "B", "email": "a@x.co",
            "password1": "ClaveSegura#2026", "password2": "ClaveSegura#2026",
            "experiencia_anios": 1, "descripcion": "x",
        })
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Usuario.objects.filter(username="sinservicio").exists())

    def test_login_redirige_por_rol(self):
        for usuario, destino in ((self.cliente, "mis_solicitudes"), (self.w.usuario, "mis_trabajos"), (self.admin, "panel")):
            self.client.logout()
            r = self.client.post(reverse("login"), {"username": usuario.username, "password": "Clave12345!"})
            self.assertRedirects(r, reverse("mi_panel"), fetch_redirect_response=False)
            self.assertRedirects(self.client.get(reverse("mi_panel")), reverse(destino))

    def test_acceso_por_rol_cp04(self):
        """CP-04 / RNF-02: cada rol solo entra a lo suyo."""
        self.entrar(self.cliente)
        self.assertEqual(self.client.get(reverse("panel")).status_code, 403)
        self.assertEqual(self.client.get(reverse("mis_trabajos")).status_code, 403)
        self.entrar(self.w.usuario)
        self.assertEqual(self.client.get(reverse("catalogo")).status_code, 403)
        self.assertEqual(self.client.get(reverse("panel_pagos")).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("panel")).status_code, 302)  # al login

    def test_cliente_no_ve_solicitudes_ajenas(self):
        s = self.nueva_solicitud()
        otro = Usuario.objects.create_user("otro", password="Clave12345!", rol=Usuario.CLIENTE)
        self.entrar(otro)
        self.assertEqual(self.client.get(reverse("solicitud_detalle", args=[s.pk])).status_code, 404)

    def test_flujo_completo_por_pantallas(self):
        # cliente solicita
        self.entrar(self.cliente)
        self.assertEqual(self.client.get(reverse("catalogo")).status_code, 200)
        r = self.client.post(reverse("solicitar", args=[self.plomeria.pk]),
                             {"direccion": "Cra 5 # 10-20", "descripcion": "Grifo dañado"})
        s = Solicitud.objects.get()
        self.assertRedirects(r, reverse("solicitud_detalle", args=[s.pk]))
        self.assertEqual(s.estado, "ASIGNADA")
        self.assertContains(self.client.get(reverse("solicitud_detalle", args=[s.pk])), "Carlos")
        # trabajador termina
        self.entrar(self.w.usuario)
        self.assertContains(self.client.get(reverse("mis_trabajos")), "Grifo dañado")
        self.client.post(reverse("trabajo_terminar", args=[s.pk]))
        s.refresh_from_db()
        self.assertEqual(s.estado, "TERMINADA")
        # cliente confirma sin puntaje (falla) y luego con puntaje
        self.entrar(self.cliente)
        r = self.client.post(reverse("solicitud_confirmar", args=[s.pk]), {"comentario": "ok"})
        self.assertEqual(r.status_code, 200)
        s.refresh_from_db()
        self.assertEqual(s.estado, "TERMINADA")
        self.client.post(reverse("solicitud_confirmar", args=[s.pk]), {"puntaje": "5", "comentario": "Excelente"})
        s.refresh_from_db()
        self.assertEqual(s.estado, "PAGADA")
        self.assertContains(self.client.get(reverse("solicitud_detalle", args=[s.pk])), "Pago simulado liberado")
        # trabajador califica al cliente
        self.entrar(self.w.usuario)
        self.assertEqual(self.client.get(reverse("trabajo_calificar", args=[s.pk])).status_code, 200)
        self.client.post(reverse("trabajo_calificar", args=[s.pk]), {"puntaje": "4"})
        self.assertEqual(Calificacion.objects.count(), 2)
        self.assertEqual(self.client.get(reverse("perfil_trabajador")).status_code, 200)

    def test_panel_empresa(self):
        pendiente = crear_trabajador("nuevo1", self.pintura, estado="PENDIENTE")
        s = self.nueva_solicitud(self.pintura)
        self.entrar(self.admin)
        for nombre in ("panel", "panel_trabajadores", "panel_solicitudes", "panel_pagos"):
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 200, nombre)
        self.assertEqual(self.client.get(reverse("panel_trabajadores") + "?estado=PENDIENTE").status_code, 200)
        # aprobar desde el panel asigna la solicitud en espera (CP-03 / RF-04)
        self.client.post(reverse("panel_trabajador_accion", args=[pendiente.pk, "aprobar"]))
        pendiente.refresh_from_db()
        s.refresh_from_db()
        self.assertEqual(pendiente.estado, "APROBADO")
        self.assertEqual(s.estado, "ASIGNADA")
        # suspender y reactivar
        self.client.post(reverse("panel_trabajador_accion", args=[pendiente.pk, "suspender"]))
        pendiente.refresh_from_db()
        self.assertEqual(pendiente.estado, "SUSPENDIDO")
        self.client.post(reverse("panel_trabajador_accion", args=[pendiente.pk, "reactivar"]))
        pendiente.refresh_from_db()
        self.assertEqual(pendiente.estado, "APROBADO")

    def test_asignar_desde_panel(self):
        """RF-09: la empresa asigna manualmente (o reintenta) las solicitudes pendientes."""
        s = self.nueva_solicitud(self.pintura)
        self.assertEqual(s.estado, "PENDIENTE")
        self.entrar(self.admin)
        # sin candidatos: el reintento automático avisa y no cambia nada
        self.client.post(reverse("panel_solicitud_asignar", args=[s.pk]))
        s.refresh_from_db()
        self.assertEqual(s.estado, "PENDIENTE")
        # llega un pintor aprobado: aparece como candidato y se asigna a mano
        pintor = crear_trabajador("pintor2", self.pintura)
        self.assertContains(self.client.get(reverse("panel_solicitudes")), "Pintor2")
        self.client.post(reverse("panel_solicitud_asignar", args=[s.pk]), {"trabajador": pintor.pk})
        s.refresh_from_db()
        self.assertEqual((s.estado, s.trabajador), ("ASIGNADA", pintor))

    def test_redireccion_next_segura(self):
        pendiente = crear_trabajador("nuevo2", self.pintura, estado="PENDIENTE")
        self.entrar(self.admin)
        r = self.client.post(reverse("panel_trabajador_accion", args=[pendiente.pk, "aprobar"]),
                             {"next": "https://sitio-malo.example/robar"})
        self.assertRedirects(r, reverse("panel_trabajadores"), fetch_redirect_response=False)

    def test_acciones_solo_post(self):
        self.entrar(self.admin)
        r = self.client.get(reverse("panel_trabajador_accion", args=[self.w.pk, "suspender"]))
        self.assertEqual(r.status_code, 405)

    def test_cancelar_desde_pantalla(self):
        s = self.nueva_solicitud()
        self.entrar(self.cliente)
        self.client.post(reverse("solicitud_cancelar", args=[s.pk]))
        s.refresh_from_db()
        self.assertEqual(s.estado, "CANCELADA")

    def test_formato_pesos(self):
        from .templatetags.formato import cop
        self.assertEqual(cop(Decimal("200000")), "$200.000")
        self.assertEqual(cop(Decimal("1250000.00")), "$1.250.000")
