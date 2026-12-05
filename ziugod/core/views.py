"""Project-level views."""

from django.contrib.auth import views as auth_views
from django.views.decorators.debug import sensitive_variables

from features.vault.views import after_sign_in

from .forms import SignInForm


class LoginView(auth_views.LoginView):
    authentication_form = SignInForm

    @sensitive_variables()
    def form_valid(self, form):
        # Django signs the user in; then their private notes are unlocked.
        response = super().form_valid(form)
        return after_sign_in(self.request, response, form.cleaned_data["password"])

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        # Django adds its own "site" (the request host), which would hide the
        # one from core.context_processors: no avatar, name or hostname.
        context.pop("site", None)
        return context
