"""
Configuración de ServiPro.

Todo lo que cambia entre tu computador y el servidor se lee de variables de
entorno (ver .env.example). Sin variables, la app arranca en modo desarrollo.
"""
import os
from pathlib import Path

import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent

# --- Seguridad -------------------------------------------------------------
DEBUG = os.environ.get("DEBUG", "True").lower() in ("1", "true", "yes")

SECRET_KEY = os.environ.get("SECRET_KEY")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "clave-solo-para-desarrollo-no-usar-en-produccion"
    else:
        raise RuntimeError("Define la variable de entorno SECRET_KEY en producción.")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("ALLOWED_HOSTS", "").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]

# Render expone su dominio en esta variable.
_render_host = os.environ.get("RENDER_EXTERNAL_HOSTNAME")
if _render_host:
    ALLOWED_HOSTS.append(_render_host)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_render_host}")

# PythonAnywhere: define PYTHONANYWHERE_DOMAIN (ej. usuario.pythonanywhere.com)
_pa_host = os.environ.get("PYTHONANYWHERE_DOMAIN")
if _pa_host:
    ALLOWED_HOSTS.append(_pa_host)
    CSRF_TRUSTED_ORIGINS.append(f"https://{_pa_host}")

if DEBUG:
    ALLOWED_HOSTS += ["localhost", "127.0.0.1", "testserver"]
else:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = os.environ.get("SECURE_COOKIES", "True").lower() in ("1", "true", "yes")
    CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE

# --- Aplicaciones ----------------------------------------------------------
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "core",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "servipro.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "core.context.alertas_admin",
            ],
        },
    },
]

WSGI_APPLICATION = "servipro.wsgi.application"

# --- Base de datos ---------------------------------------------------------
# Sin DATABASE_URL usa SQLite (archivo db.sqlite3). Con DATABASE_URL usa
# PostgreSQL u otro motor.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

# --- Usuarios y autenticación ----------------------------------------------
AUTH_USER_MODEL = "core.Usuario"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "mi_panel"
LOGOUT_REDIRECT_URL = "inicio"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Idioma y zona horaria -------------------------------------------------
LANGUAGE_CODE = "es-co"
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True

# --- Archivos estáticos ----------------------------------------------------
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Reglas de negocio (ver Parte 1.4 de la guía) --------------------------
COMISION_PORCENTAJE = int(os.environ.get("COMISION_PORCENTAJE", "15"))      # RN-03
UMBRAL_CALIFICACION = float(os.environ.get("UMBRAL_CALIFICACION", "4.0"))  # RN-06
MIN_CALIFICACIONES = int(os.environ.get("MIN_CALIFICACIONES", "3"))        # RN-06
