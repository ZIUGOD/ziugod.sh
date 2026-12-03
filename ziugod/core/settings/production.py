"""Production settings."""

from django.core.exceptions import ImproperlyConfigured

from core import config

from .base import *  # noqa: F403

DEBUG = False

if not SECRET_KEY:  # noqa: F405
    raise ImproperlyConfigured("SECRET_KEY must be set in production")

if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured("ALLOWED_HOSTS must be set in production")

# Static files served by WhiteNoise (compressed + hashed file names).
MIDDLEWARE.insert(1, "whitenoise.middleware.WhiteNoiseMiddleware")  # noqa: F405

STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

# HTTPS / cookies
# Enable when running behind a reverse proxy that terminates TLS and sets
# the X-Forwarded-Proto header.
if config.USE_X_FORWARDED_PROTO:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# SSL_REDIRECT=false only for trying production settings locally over HTTP;
# secure cookies follow it, otherwise login/CSRF would fail without HTTPS.
SECURE_SSL_REDIRECT = config.SSL_REDIRECT
SESSION_COOKIE_SECURE = config.SSL_REDIRECT
CSRF_COOKIE_SECURE = config.SSL_REDIRECT
SESSION_COOKIE_HTTPONLY = True
SECURE_HSTS_SECONDS = config.HSTS_SECONDS
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
