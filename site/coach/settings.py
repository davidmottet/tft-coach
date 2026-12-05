import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env(name, default=""):
    return os.environ.get(name, default).strip()


def env_list(name, default=""):
    return [x.strip() for x in env(name, default).split(",") if x.strip()]


# local : poste de développement, compte de test.
# lan : installation privée derrière un reverse proxy, secrets obligatoires, connexion automatique possible (COACH_SOLO_USER).
# production : site public, comptes obligatoires, inscription au choix (COACH_SIGNUP).
COACH_ENV = env("COACH_ENV", "local")
if COACH_ENV not in ("local", "lan", "production"):
    raise ImproperlyConfigured("COACH_ENV vaut local, lan ou production.")
PRODUCTION = COACH_ENV == "production"
STRICT = COACH_ENV in ("lan", "production")
DEBUG = False

SECRET_KEY = env("COACH_SECRET_KEY")
if not SECRET_KEY:
    if STRICT:
        raise ImproperlyConfigured("COACH_SECRET_KEY est obligatoire hors du mode local.")
    SECRET_KEY = "cle-locale-uniquement-pas-pour-la-production"
if STRICT and env("COACH_DB_PASSWORD") in ("", "coach-local"):
    raise ImproperlyConfigured("Choisis un vrai COACH_DB_PASSWORD hors du mode local.")

# Connexion automatique sous ce nom, sans mot de passe : réservé à un réseau privé.
COACH_SOLO_USER = env("COACH_SOLO_USER")
if PRODUCTION and COACH_SOLO_USER:
    raise ImproperlyConfigured("COACH_SOLO_USER est interdit en production : tout visiteur serait connecté.")

# Inscription ouverte à tous : oui par défaut en local, non ailleurs (COACH_SIGNUP=1 pour l'ouvrir).
# Sans objet avec COACH_SOLO_USER, puisque tout visiteur est déjà connecté.
COACH_SIGNUP_OPEN = (env("COACH_SIGNUP") or ("1" if COACH_ENV == "local" else "0")) == "1" and not COACH_SOLO_USER
COACH_SIGNUP_PER_DAY = 5                           # comptes créés par adresse IP et par jour

ALLOWED_HOSTS = list({*env_list("COACH_ALLOWED_HOSTS", "localhost,127.0.0.1"), "localhost"})
CSRF_TRUSTED_ORIGINS = env_list("COACH_CSRF_ORIGINS")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "coaching",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "coaching.middleware.SoloUserMiddleware",
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "coach.urls"
WSGI_APPLICATION = "coach.wsgi.application"

TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates",
    "APP_DIRS": True,
    "OPTIONS": {"context_processors": [
        "django.template.context_processors.request",
        "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages",
        "coaching.context.nav",
    ]},
}]

DATABASES = {"default": {
    "ENGINE": "django.db.backends.postgresql",
    "HOST": env("COACH_DB_HOST", "db"),
    "NAME": "coach",
    "USER": "coach",
    "PASSWORD": env("COACH_DB_PASSWORD", "coach-local"),
}}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

LANGUAGE_CODE = "fr"
TIME_ZONE = "Europe/Paris"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

SESSION_COOKIE_AGE = 60 * 60 * 24 * 365            # un an : on ne se reconnecte pas à chaque séance
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
if STRICT:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
if PRODUCTION:
    SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365       # le site public ne se sert qu'en HTTPS

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}

# Réglages du site
COACH_TEST_USER = env("COACH_TEST_USER")
COACH_TEST_PASSWORD = env("COACH_TEST_PASSWORD")
COACH_ADMIN_USER = env("COACH_ADMIN_USER")
COACH_ADMIN_PASSWORD = env("COACH_ADMIN_PASSWORD")
COACH_CARNET_URL = env("COACH_CARNET_URL")         # adresse du carnet de référence (facultatif)
COACH_PASS_SCORE = 80                              # % de bonnes réponses pour valider une leçon
COACH_DRILL_SCORE = 90                             # % pour qu'une série d'entraînement compte
COACH_DRILL_RUNS = 2                               # séries réussies d'affilée pour dire « acquis »
