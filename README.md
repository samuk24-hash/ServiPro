# ServiPro — Plataforma web de servicios de remodelación y mantenimiento

Proyecto final · Universidad Tecnológica de Pereira · Tecnología en Desarrollo de Software

ServiPro es una plataforma donde una **empresa formal** respalda a **profesionales independientes** que ella misma aprobó.
El cliente pide un servicio, el sistema le asigna un profesional verificado y el pago (simulado) solo se libera cuando el
cliente confirma que quedó conforme. Construida con **Django 5.2** + Bootstrap 5.

> Los pagos son **simulados**: no se procesa dinero real (así lo define el alcance de la Sec. 4 de la plantilla).

## Qué hace cada rol

| Rol | Funciones |
|---|---|
| **Cliente** | Registrarse, ver el catálogo, solicitar un servicio, seguir su estado, cancelar, confirmar conformidad y calificar. |
| **Trabajador** | Registrarse (queda *pendiente* hasta ser aprobado), ver sus trabajos, marcarlos como terminados, calificar al cliente, cambiar su disponibilidad. |
| **Empresa (admin)** | Panel con indicadores; aprobar / rechazar / suspender / reactivar trabajadores; asignar solicitudes pendientes (automática o manual); ver pagos simulados y comisión. |

Reglas automáticas: asignación al trabajador aprobado con menos trabajos activos y mejor calificación · comisión del 15 % ·
calificación obligatoria de 1 a 5 · suspensión automática si el promedio baja de 4,0 con al menos 3 calificaciones.

## Cuentas de demostración

Se crean con `seed_demo --demo` (o con `SEED_DEMO=true` al desplegar). Contraseña de todas: `Demo12345!`

| Usuario | Rol | Nota |
|---|---|---|
| `admin` | Empresa | Contraseña = variable `ADMIN_PASSWORD` (por defecto `Admin12345!`) |
| `cliente1` | Cliente | Ya tiene 3 solicitudes de ejemplo |
| `plomero1`, `electricista1`, `pintor1`, `albanil1`, `carpintero1`, `todero1` | Trabajador | Aprobados |
| `pendiente1`, `pendiente2` | Trabajador | En espera de aprobación (para probar el filtro) |

**Recorrido sugerido para la demo (5 min):** ingresar como `pendiente1` (ver aviso de revisión) → como `admin` aprobarlo →
como `cliente1` solicitar un servicio → como el trabajador asignado marcarlo terminado → como `cliente1` confirmar y calificar →
como `admin` ver el pago simulado y la comisión.

## Ejecutar en tu computador

Requiere Python 3.10 o superior.

```bash
python -m venv venv
# Windows:  venv\Scripts\activate        macOS/Linux:  source venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo --demo
python manage.py runserver
```

Abre http://127.0.0.1:8000 e ingresa con las cuentas de arriba.

## Pruebas automáticas

```bash
python manage.py test
```

29 pruebas cubren las reglas de negocio, el control de acceso por rol y el flujo completo por pantallas. Cada una indica el
caso de la guía (CP-xx) o el requisito (RF-xx) que verifica: úsalas como evidencia en la Sec. 9 y la Sec. 14 de la plantilla.

## Publicarla en internet

### Opción A — PythonAnywhere (recomendada para una entrega académica: gratis y los datos no se borran)

1. Crea una cuenta gratuita en pythonanywhere.com. Sube este proyecto (`git clone` o sube el .zip y descomprímelo en `~/servipro`).
2. En una consola **Bash**:
   ```bash
   cd ~/servipro
   mkvirtualenv servipro --python=python3.12     # usa una versión 3.10+ disponible
   pip install -r requirements.txt
   python manage.py collectstatic --noinput
   python manage.py migrate
   export ADMIN_PASSWORD='una-clave-segura' SEED_DEMO=true
   python manage.py seed_demo
   ```
3. Pestaña **Web** → *Add a new web app* → *Manual configuration* → misma versión de Python.
   En *Virtualenv* escribe `/home/TU_USUARIO/.virtualenvs/servipro`.
4. Abre el archivo WSGI (enlace en la pestaña Web), bórralo todo y pega:
   ```python
   import os, sys
   ruta = "/home/TU_USUARIO/servipro"
   if ruta not in sys.path:
       sys.path.insert(0, ruta)
   os.environ["DJANGO_SETTINGS_MODULE"] = "servipro.settings"
   os.environ["DEBUG"] = "False"
   os.environ["SECRET_KEY"] = "pega-aqui-una-clave-larga-y-aleatoria"
   os.environ["PYTHONANYWHERE_DOMAIN"] = "TU_USUARIO.pythonanywhere.com"
   from django.core.wsgi import get_wsgi_application
   application = get_wsgi_application()
   ```
5. Pulsa **Reload**. Tu sitio queda en `https://TU_USUARIO.pythonanywhere.com`.

### Opción B — Render

1. Sube el proyecto a un repositorio de GitHub.
2. En render.com: **New + → Blueprint**, elige el repositorio y pulsa *Apply*. `render.yaml` ya define todo.
3. Cuando termine, abre la URL. La contraseña de `admin` está en *Environment → ADMIN_PASSWORD*.

⚠️ En el plan gratuito de Render el disco es temporal: la base SQLite se reinicia en cada despliegue/reinicio (los datos de
demostración se vuelven a crear solos). Para conservar los datos, crea una base PostgreSQL gratuita (Neon o Supabase) y
pega su URL en la variable `DATABASE_URL`. El servicio gratuito también "se duerme" tras un rato sin visitas.

### Opción C — Railway, Heroku u otro

Incluye `Procfile` (gunicorn + migraciones). Define las variables de la tabla siguiente.

## Variables de entorno

| Variable | Para qué | Valor por defecto |
|---|---|---|
| `DEBUG` | `False` en producción | `True` |
| `SECRET_KEY` | Clave secreta (**obligatoria** si `DEBUG=False`) | — |
| `ALLOWED_HOSTS` | Dominios permitidos, separados por coma | (se detectan Render y PythonAnywhere) |
| `DATABASE_URL` | Base de datos PostgreSQL/otra | SQLite local |
| `ADMIN_USERNAME` / `ADMIN_PASSWORD` | Cuenta de la empresa que crea `seed_demo` | `admin` / `Admin12345!` |
| `SEED_DEMO` | `true` crea usuarios y solicitudes de ejemplo | desactivado |
| `COMISION_PORCENTAJE` | Comisión de la empresa (RN-03) | `15` |
| `UMBRAL_CALIFICACION` | Promedio mínimo para seguir activo (RN-06) | `4.0` |
| `MIN_CALIFICACIONES` | Calificaciones necesarias antes de evaluar la suspensión | `3` |

Antes de publicar: cambia la contraseña de `admin`, define una `SECRET_KEY` propia y, si no quieres cuentas de ejemplo
abiertas al público, pon `SEED_DEMO=false`.

## Estructura y dónde está cada cosa

```
servipro/            configuración (settings.py lee las variables de entorno)
core/
  models.py          Usuario, Servicio, Trabajador, Solicitud, PagoSimulado, Calificacion
  services.py        TODAS las reglas de negocio (RN-01 a RN-07)
  views.py           una vista por pantalla, separadas por rol
  forms.py           registro, solicitud y calificación
  admin.py           administración de Django (aprobación masiva de trabajadores)
  tests.py           29 pruebas automáticas
  management/commands/seed_demo.py   servicios, cuenta de la empresa y datos de ejemplo
templates/           pantallas: cliente/, trabajador/, panel/, auth/
static/css/          estilos
```

### Si cambias algo, ¿dónde se toca?

| Quiero cambiar… | Archivo |
|---|---|
| Comisión, umbral de calificación, criterio de asignación | `core/services.py` (o las variables de entorno) |
| Servicios y precios del catálogo | Panel `/django-admin/` → Servicios, o `seed_demo.py` |
| Campos de la base de datos | `core/models.py` + `python manage.py makemigrations` |
| Una pantalla | `templates/…` y su vista en `core/views.py` |
| Colores y estilo | `static/css/servipro.css` |

Cada cambio también debe reflejarse en la plantilla del proyecto: consulta el **mapa de trazabilidad** (Parte 6) de la
guía `ServiPro_Guia_Desarrollo.docx` para saber qué sección actualizar.

## Diferencias con la guía de desarrollo

Al construir la app se hicieron tres mejoras; actualiza la Parte 3 de la guía y el diagrama ER (Sec. 14) si los usas:

- El trabajador tiene además el estado **RECHAZADO** (la empresa puede rechazar un perfil, no solo dejarlo pendiente).
- La solicitud guarda el **precio acordado** al crearse, para que un cambio posterior de precio no altere el pago.
- La empresa puede **asignar manualmente** las solicitudes pendientes, además de la asignación automática.
