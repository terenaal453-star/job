import os
import sys
from pathlib import Path
from urllib.parse import urlparse
from dotenv import load_dotenv
from django.core.management.utils import get_random_secret_key

BASE_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BASE_DIR.parent

load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(BASE_DIR / ".env")

TESTING = "pytest" in sys.modules or "test" in sys.argv


def _env_bool(name: str, default: bool = False) -> bool:
    val = os.getenv(name)
    if val is None:
        return default
    return val.strip().lower() in {"1", "true", "yes", "on"}


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.getenv(name, "").strip()
    if not raw:
        return default
    return [item.strip() for item in raw.split(",") if item.strip()]


DEBUG = _env_bool("DJANGO_DEBUG", True)

_env_secret = os.getenv("DJANGO_SECRET_KEY", "").strip()
if _env_secret and not _env_secret.startswith("change-me"):
    SECRET_KEY = _env_secret
elif DEBUG or TESTING:
    _dev_secret_file = BASE_DIR / ".dev_secret"
    if _dev_secret_file.exists():
        SECRET_KEY = _dev_secret_file.read_text(encoding="utf-8").strip()
    else:
        SECRET_KEY = get_random_secret_key()
        _dev_secret_file.write_text(SECRET_KEY, encoding="utf-8")
        os.chmod(_dev_secret_file, 0o600)
else:
    raise RuntimeError("DJANGO_SECRET_KEY must be set in production when DJANGO_DEBUG=False.")

ALLOWED_HOSTS = _env_list("DJANGO_ALLOWED_HOSTS", ["localhost", "127.0.0.1", "testserver"])

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "rest_framework.authtoken",
    "corsheaders",
    "django_filters",
    "django_celery_beat",
    # JobPilot modular apps
    "apps.accounts",
    "apps.candidates",
    "apps.resumes",
    "apps.skills",
    "apps.companies",
    "apps.job_sources",
    "apps.jobs",
    "apps.matching",
    "apps.ai_services",
    "apps.candidate_memory",
    "apps.applications",
    "apps.browser_automation",
    "apps.notifications",
    "apps.analytics",
    "apps.audit",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "core.middleware.NormalizeApiTrailingSlashMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

DATABASE_URL = os.getenv("DATABASE_URL", "").strip()
DB_IS_POSTGRES = False

# Optional persistent data root (used by Desktop app: %LOCALAPPDATA%\JobPilot,
# ~/.local/share/JobPilot, or ~/Library/Application Support/JobPilot)
DATA_ROOT_ENV = os.getenv("JOBPILOT_DATA_DIR", "").strip()
DATA_ROOT = Path(DATA_ROOT_ENV).expanduser().resolve() if DATA_ROOT_ENV else BASE_DIR
DATA_ROOT.mkdir(parents=True, exist_ok=True)

if DATABASE_URL and DATABASE_URL.startswith(("postgres://", "postgresql://")):
    parsed = urlparse(DATABASE_URL)
    DB_IS_POSTGRES = True
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": parsed.path.lstrip("/") or "jobpilot",
            "USER": parsed.username or "jobpilot",
            "PASSWORD": parsed.password or "",
            "HOST": parsed.hostname or "localhost",
            "PORT": str(parsed.port or 5432),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": DATA_ROOT / "db.sqlite3",
            "OPTIONS": {"timeout": 30},
        }
    }

ENABLE_PGVECTOR = _env_bool("ENABLE_PGVECTOR", True) and DB_IS_POSTGRES

AUTH_USER_MODEL = "accounts.User"

PASSWORD_HASHERS = [
    "core.hashers.FastTestArgon2PasswordHasher" if TESTING else "core.hashers.JobPilotArgon2PasswordHasher",
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Kolkata"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_ROOT = Path(os.getenv("MEDIA_ROOT", str(DATA_ROOT / "media")))
if not MEDIA_ROOT.is_absolute():
    MEDIA_ROOT = (DATA_ROOT / MEDIA_ROOT).resolve()
MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
MEDIA_URL = "/protected-media/"

EXPORT_ROOT = Path(os.getenv("EXPORT_ROOT", str(DATA_ROOT / "exports")))
if not EXPORT_ROOT.is_absolute():
    EXPORT_ROOT = (DATA_ROOT / EXPORT_ROOT).resolve()
EXPORT_ROOT.mkdir(parents=True, exist_ok=True)

BROWSER_PROFILE_ROOT = Path(os.getenv("BROWSER_PROFILE_ROOT", str(DATA_ROOT / "browser_profiles")))
if not BROWSER_PROFILE_ROOT.is_absolute():
    BROWSER_PROFILE_ROOT = (DATA_ROOT / BROWSER_PROFILE_ROOT).resolve()
BROWSER_PROFILE_ROOT.mkdir(parents=True, exist_ok=True)

LOG_DIR = DATA_ROOT / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# CORS & CSRF
CORS_ALLOWED_ORIGINS = _env_list(
    "DJANGO_CORS_ALLOWED_ORIGINS",
    ["http://localhost:3000", "http://127.0.0.1:3000"],
)
CORS_ALLOW_CREDENTIALS = True
CSRF_TRUSTED_ORIGINS = _env_list(
    "CSRF_TRUSTED_ORIGINS",
    ["http://localhost:3000", "http://127.0.0.1:3000"],
)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_NAME = "jobpilot_sessionid"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 14  # 14 days max (Remember Me); non-Remember Me expires in 12h / browser close
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SHORT_SESSION_AGE_SECONDS = 60 * 60 * 12
REMEMBER_ME_AGE_SECONDS = 60 * 60 * 24 * 14
CSRF_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

if not DEBUG and not TESTING:
    SESSION_COOKIE_SECURE = _env_bool("SESSION_COOKIE_SECURE", True)
    CSRF_COOKIE_SECURE = _env_bool("CSRF_COOKIE_SECURE", True)
    SECURE_SSL_REDIRECT = _env_bool("SECURE_SSL_REDIRECT", True)
    SECURE_HSTS_SECONDS = int(os.getenv("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", True)
    SECURE_HSTS_PRELOAD = _env_bool("SECURE_HSTS_PRELOAD", True)
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# Frontend URL & Email Delivery (for email verification, password reset & security alerts)
FRONTEND_BASE_URL = os.getenv("FRONTEND_BASE_URL", "http://localhost:3000").strip()
DEFAULT_FROM_EMAIL = os.getenv("DEFAULT_FROM_EMAIL", "noreply@jobpilot.local").strip()
EMAIL_HOST = os.getenv("EMAIL_HOST", "").strip()
EMAIL_PORT = int(os.getenv("EMAIL_PORT", "587"))
EMAIL_USE_TLS = _env_bool("EMAIL_USE_TLS", True)
EMAIL_HOST_USER = os.getenv("EMAIL_HOST_USER", "").strip()
EMAIL_HOST_PASSWORD = os.getenv("EMAIL_HOST_PASSWORD", "").strip()
EMAIL_FILE_PATH = str(LOG_DIR / "emails")
Path(EMAIL_FILE_PATH).mkdir(parents=True, exist_ok=True)
if os.getenv("EMAIL_BACKEND", "").strip():
    EMAIL_BACKEND = os.getenv("EMAIL_BACKEND").strip()
elif EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
elif TESTING:
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
else:
    EMAIL_BACKEND = "django.core.mail.backends.filebased.EmailBackend"

# File Upload Limits
MAX_RESUME_UPLOAD_MB = int(os.getenv("MAX_RESUME_UPLOAD_MB", "10"))
MAX_RESUME_UPLOAD_BYTES = MAX_RESUME_UPLOAD_MB * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_RESUME_UPLOAD_BYTES + (2 * 1024 * 1024)
FILE_UPLOAD_MAX_MEMORY_SIZE = MAX_RESUME_UPLOAD_BYTES

# Authentication is REQUIRED by default.
# LocalDefaultUserAuthentication is ONLY permitted when DEBUG=True and AUTH_REQUIRED=False explicitly.
AUTH_REQUIRED = _env_bool("AUTH_REQUIRED", True)
if not DEBUG and not TESTING:
    AUTH_REQUIRED = True

_AUTH_CLASSES = [
    "rest_framework.authentication.SessionAuthentication",
]
if DEBUG and not AUTH_REQUIRED:
    _AUTH_CLASSES.append("core.authentication.LocalDefaultUserAuthentication")

# DRF
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": _AUTH_CLASSES,
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardResultsSetPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_THROTTLE_CLASSES": [] if TESTING else [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/minute",
        "user": "600/minute",
        "auth": "20/minute",
        "login": "10/minute",
        "register": "10/hour",
        "password_reset": "5/hour",
        "verify_email": "10/hour",
        "mfa": "10/minute",
        "apply": "30/minute",
        "upload": "20/minute",
    },
    "EXCEPTION_HANDLER": "core.exceptions.custom_exception_handler",
}

# Celery / Background Tasks
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "").strip()
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "").strip()
if not CELERY_BROKER_URL:
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True
    CELERY_BROKER_URL = "memory://"
    CELERY_RESULT_BACKEND = "cache+memory://"
else:
    CELERY_TASK_ALWAYS_EAGER = _env_bool("CELERY_TASK_ALWAYS_EAGER", False)
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = TIME_ZONE

ENABLE_LOCAL_SCHEDULER = _env_bool("ENABLE_LOCAL_SCHEDULER", not bool(os.getenv("CELERY_BROKER_URL", "").strip()))

# AI Services
AI_PROVIDER = os.getenv("AI_PROVIDER", "local").strip().lower()
OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").strip()
OLLAMA_CHAT_MODEL = os.getenv("OLLAMA_CHAT_MODEL", "llama3.1:8b").strip()
OLLAMA_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text").strip()
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "").strip()
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip()
OPENAI_CHAT_MODEL = os.getenv("OPENAI_CHAT_MODEL", "gpt-4o-mini").strip()
OPENAI_EMBED_MODEL = os.getenv("OPENAI_EMBED_MODEL", "text-embedding-3-small").strip()
ALLOW_EXTERNAL_AI_FOR_PII = _env_bool("ALLOW_EXTERNAL_AI_FOR_PII", False)

# Playwright Browser Automation
PLAYWRIGHT_HEADLESS = _env_bool("PLAYWRIGHT_HEADLESS", True)
PLAYWRIGHT_TIMEOUT_MS = int(os.getenv("PLAYWRIGHT_TIMEOUT_MS", "25000"))
AUTO_SUBMIT_WHEN_CONFIDENT = _env_bool("AUTO_SUBMIT_WHEN_CONFIDENT", True)

# Job Source Credentials (optional)
ADZUNA_APP_ID = os.getenv("ADZUNA_APP_ID", "").strip()
ADZUNA_APP_KEY = os.getenv("ADZUNA_APP_KEY", "").strip()
ADZUNA_COUNTRY = os.getenv("ADZUNA_COUNTRY", "in").strip()
RAPIDAPI_JSEARCH_KEY = os.getenv("RAPIDAPI_JSEARCH_KEY", "").strip()
SERPAPI_KEY = os.getenv("SERPAPI_KEY", "").strip()
JOOBLE_API_KEY = os.getenv("JOOBLE_API_KEY", "").strip()
CAREERJET_API_KEY = os.getenv("CAREERJET_API_KEY", "").strip()
CAREERJET_LOCALE = os.getenv("CAREERJET_LOCALE", "en_IN").strip()

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "verbose": {
            "format": "[{asctime}] {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "verbose",
        },
        "file": {
            "class": "logging.handlers.RotatingFileHandler",
            "filename": str(LOG_DIR / "jobpilot.log"),
            "maxBytes": 5 * 1024 * 1024,
            "backupCount": 3,
            "formatter": "verbose",
        },
    },
    "root": {
        "handlers": ["console", "file"],
        "level": "INFO",
    },
}
