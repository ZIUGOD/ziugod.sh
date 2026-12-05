"""Shared Django settings."""

from core import config, csp

BASE_DIR = config.BASE_DIR

SECRET_KEY = config.SECRET_KEY

ALLOWED_HOSTS = list(config.ALLOWED_HOSTS)

CSRF_TRUSTED_ORIGINS = list(config.CSRF_TRUSTED_ORIGINS)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "features.notes",
    "features.security",
    "features.vault",
]

MIDDLEWARE = [
    # Must stay first: answers load balancer probes before host validation
    # and the HTTPS redirect (see core/middleware.py).
    "core.middleware.HealthCheckMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "features.vault.middleware.VaultMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "features.security.middleware.LoginThrottleMiddleware",
]

ROOT_URLCONF = "core.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.template.context_processors.csp",
                "django.contrib.messages.context_processors.messages",
                "core.context_processors.site",
            ],
        },
    },
]

WSGI_APPLICATION = "core.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": config.DATABASE_PATH,
        "OPTIONS": {
            # Deleted data is overwritten with zeros, so text that was replaced
            # (or encrypted) does not stay readable inside the file.
            "init_command": "PRAGMA secure_delete=ON;",
            # A transaction takes the write lock as it starts, so that what it
            # reads (is this title free?) still holds when it writes. Others
            # wait for up to `timeout` seconds.
            "transaction_mode": "IMMEDIATE",
            "timeout": 20,
        },
    }
}

_CSP = csp.policy(
    templates=BASE_DIR / "templates",
    note_images=config.MARKDOWN_IMAGES,
    avatar_url=config.SITE_AVATAR_URL,
)
SECURE_CSP = _CSP if config.CSP_ENABLED and not config.CSP_REPORT_ONLY else {}
SECURE_CSP_REPORT_ONLY = _CSP if config.CSP_ENABLED and config.CSP_REPORT_ONLY else {}

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": config.PASSWORD_MIN_LENGTH},
    },
    {
        "NAME": "core.passwords.MaximumLengthValidator",
        "OPTIONS": {"max_length": config.PASSWORD_MAX_LENGTH},
    },
    {
        "NAME": "core.passwords.ComplexityValidator",
        "OPTIONS": {
            "lowercase": config.PASSWORD_MIN_LOWERCASE,
            "uppercase": config.PASSWORD_MIN_UPPERCASE,
            "digits": config.PASSWORD_MIN_DIGITS,
            "symbols": config.PASSWORD_MIN_SYMBOLS,
            "unique": config.PASSWORD_MIN_UNIQUE,
        },
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]

LANGUAGE_CODE = config.LANGUAGE_CODE
TIME_ZONE = config.TIME_ZONE
USE_TZ = True
USE_I18N = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

LOGIN_REDIRECT_URL = "index"
LOGIN_URL = "login"
LOGOUT_REDIRECT_URL = "login"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {
            "format": "{asctime} {levelname} {name}: {message}",
            "style": "{",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "default",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": config.LOG_LEVEL,
    },
}
