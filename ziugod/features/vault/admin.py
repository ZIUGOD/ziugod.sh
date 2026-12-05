"""Django's user admin, with the live password requirements, and remembering
when a password was chosen by somebody other than its owner."""

from django.contrib import admin
from django.contrib.auth import forms as auth_forms
from django.contrib.auth import get_user_model
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin
from django.shortcuts import redirect
from django.views.decorators.debug import sensitive_variables

from core.passwords import PERSONAL_ATTRIBUTES, limit_length, show_checklist

from .models import AssignedPassword

User = get_user_model()


def _mark_assigned(user) -> None:
    if user.has_usable_password():
        AssignedPassword.objects.get_or_create(user=user)


class UserCreationForm(auth_forms.AdminUserCreationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        limit_length(self, "password1", "password2")
        show_checklist(
            self, "password1", "password2", personal_fields=PERSONAL_ATTRIBUTES
        )


class PasswordResetForm(auth_forms.AdminPasswordChangeForm):
    def __init__(self, user, *args, **kwargs):
        super().__init__(user, *args, **kwargs)
        limit_length(self, "password1", "password2")
        show_checklist(self, "password1", "password2", user=user)

    @sensitive_variables()
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            _mark_assigned(user)
        return user


admin.site.unregister(User)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    add_form = UserCreationForm
    change_password_form = PasswordResetForm
    change_user_password_template = "admin/vault/change_password.html"

    class Media:
        css = {"all": ("core/css/password.css",)}
        js = ("core/js/limit.js",)
        js = ("core/js/password.js",)

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change:
            _mark_assigned(obj)

    def user_change_password(self, request, id, form_url=""):
        # One's own password goes through the site page, which also locks the
        # vault again with the new one.
        if str(id) == str(request.user.pk):
            return redirect("password_change")
        return super().user_change_password(request, id, form_url)
