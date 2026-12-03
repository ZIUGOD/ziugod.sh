"""Development settings."""

from .base import *  # noqa: F403

DEBUG = True

if not SECRET_KEY:  # noqa: F405
    # Insecure key, acceptable only for local development and tests.
    SECRET_KEY = "insecure-development-key-do-not-use-in-production"

if not ALLOWED_HOSTS:  # noqa: F405
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", "testserver"]
