from django.apps import AppConfig


class SecurityConfig(AppConfig):
    name = "features.security"
    default_auto_field = "django.db.models.BigAutoField"

    def ready(self):
        from . import throttle

        throttle.connect()
