"""Mounted under accounts/, before Django's own authentication URLs."""

from django.urls import path

from . import views

urlpatterns = [
    path("vault/", views.overview, name="vault"),
    path("vault/setup/", views.setup, name="vault_setup"),
    path("vault/unlock/", views.unlock, name="vault_unlock"),
    path("vault/recover/", views.recover, name="vault_recover"),
    path("vault/code/", views.new_code, name="vault_new_code"),
    path("vault/lock/", views.lock, name="vault_lock"),
    # Wins over Django's view of the same address (first match).
    path(
        "password_change/", views.PasswordChangeView.as_view(), name="password_change"
    ),
]
