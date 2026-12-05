"""The vault pages, and what happens to a vault on sign-in and password change.

Django's authentication is left as it is: these only use the password at the
moments it is typed, to lock and open the user's notes key.
"""

from urllib.parse import urlencode

from django.contrib.auth import update_session_auth_hash
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import HttpResponseRedirect
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters, sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from . import keys
from .forms import PasswordChangeForm, PasswordForm, RecoveryForm, SetupForm
from .models import AssignedPassword, Vault
from .notes import readable_in_database, seal_pending


def _vault_of(user) -> Vault | None:
    return Vault.objects.filter(user=user).first()


def _next(request, fallback: str = "vault") -> str:
    """Where to go afterwards: "next", if it stays on this site."""
    url = request.POST.get("next") or request.GET.get("next")
    if url and url_has_allowed_host_and_scheme(
        url, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return url
    return reverse(fallback)


def with_next(name: str, url: str) -> str:
    return f"{reverse(name)}?{urlencode({'next': url})}"


def _opened(request, response, key: bytes):
    """Unlock the vault in this browser, encrypting whatever still waits."""
    seal_pending(request.user, key)
    keys.unlock(request, response, key)
    return response


@sensitive_variables()
def after_sign_in(request, response, password: str):
    """Called once Django has accepted `password` and signed the user in."""
    vault = _vault_of(request.user)
    if vault is None:
        if readable_in_database(request.user).exists():
            return redirect(with_next("vault_setup", response.url))
        return response
    key = vault.open_with_password(password)
    if key is None:  # the password was reset elsewhere
        return redirect(with_next("vault_recover", response.url))
    return _opened(request, response, key)


def _show_code(request, key: bytes, code: str):
    """The only time a recovery code can be seen."""
    response = render(
        request,
        "vault/recovery_code.html",
        {"code": code, "next": _next(request)},
    )
    return _opened(request, response, key)


@login_required
@never_cache
@require_http_methods(["GET", "HEAD"])
def overview(request):
    vault = _vault_of(request.user)
    context = {
        "vault": vault,
        "unlocked": bool(vault) and vault.holds(keys.current_key(request)),
        "readable": readable_in_database(request.user).count(),
    }
    return render(request, "vault/overview.html", context)


@login_required
@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def setup(request):
    if _vault_of(request.user):
        return redirect("vault")
    assigned = AssignedPassword.objects.filter(user=request.user).exists()
    form = SetupForm(request, request.POST or None)
    if not assigned and request.method == "POST" and form.is_valid():
        try:
            _, key, code = Vault.create(request.user, form.cleaned_data["password"])
        except IntegrityError:
            # Another request set it up at the same moment: its code is the one.
            return redirect("vault")
        return _show_code(request, key, code)
    context = {
        "form": form,
        "assigned": assigned,
        "readable": readable_in_database(request.user).count(),
        "next": _next(request),
    }
    return render(request, "vault/setup.html", context)


@login_required
@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def unlock(request):
    vault = _vault_of(request.user)
    if vault is None:
        return redirect(with_next("vault_setup", _next(request)))
    form = PasswordForm(request, request.POST or None)
    if request.method == "POST" and form.is_valid():
        key = vault.open_with_password(form.cleaned_data["password"])
        if key is None:
            return redirect(with_next("vault_recover", _next(request)))
        return _opened(request, HttpResponseRedirect(_next(request)), key)
    return render(request, "vault/unlock.html", {"form": form, "next": _next(request)})


@login_required
@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def recover(request):
    vault = _vault_of(request.user)
    if vault is None:
        return redirect("vault")
    form = RecoveryForm(request, vault, request.POST or None)
    if request.method == "POST" and form.is_valid():
        password = form.cleaned_data["new_password1"]
        with transaction.atomic():
            request.user.set_password(password)
            request.user.save(update_fields=["password"])
            vault.lock_with_password(form.key, password)
            code = vault.new_recovery_code(form.key)
            vault.save()
            AssignedPassword.objects.filter(user=request.user).delete()
        update_session_auth_hash(request, request.user)
        return _show_code(request, form.key, code)
    return render(request, "vault/recover.html", {"form": form, "next": _next(request)})


@login_required
@never_cache
@sensitive_post_parameters()
@require_http_methods(["GET", "HEAD", "POST"])
@sensitive_variables()
def new_code(request):
    vault = _vault_of(request.user)
    if vault is None:
        return redirect("vault")
    form = PasswordForm(request, request.POST or None)
    if request.method == "POST" and form.is_valid():
        key = vault.open_with_password(form.cleaned_data["password"])
        if key is None:
            return redirect("vault_recover")
        code = vault.new_recovery_code(key)
        vault.save()
        return _show_code(request, key, code)
    return render(request, "vault/new_code.html", {"form": form})


@login_required
@require_POST
def lock(request):
    response = redirect("vault")
    keys.lock(request, response)
    return response


class PasswordChangeView(auth_views.PasswordChangeView):
    """Django's own, plus: the vault is locked again with the new password."""

    form_class = PasswordChangeForm

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "request": self.request}

    @sensitive_variables()
    def form_valid(self, form):
        request = self.request
        vault = _vault_of(request.user)
        key = None
        if vault:
            key = vault.open_with_password(form.cleaned_data["old_password"])
            if key is None and vault.holds(keys.current_key(request)):
                key = keys.current_key(request)
        with transaction.atomic():
            response = super().form_valid(form)
            if key:
                vault.lock_with_password(key, form.cleaned_data["new_password1"])
                vault.save()
            AssignedPassword.objects.filter(user=request.user).delete()
        if key:
            return _opened(request, response, key)
        return redirect("vault_recover") if vault else response
