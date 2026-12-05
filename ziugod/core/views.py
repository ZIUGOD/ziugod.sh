"""Project-level views."""

from django.contrib.auth import views as auth_views


class LoginView(auth_views.LoginView):
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Django adds its own "site" (the request host), which would hide the
        # one from core.context_processors: no avatar, name or hostname.
        context.pop("site", None)
        return context
