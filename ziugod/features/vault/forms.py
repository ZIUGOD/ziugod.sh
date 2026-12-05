"""Forms of the vault pages, and of changing one's own password."""

import math

from django import forms
from django.contrib.auth import forms as auth_forms
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.signals import user_login_failed
from django.core.exceptions import ValidationError
from django.views.decorators.debug import sensitive_variables

from core import config
from core.passwords import limit_length, show_checklist
from features.security.throttle import claim, release


def _claim_try(request) -> None:
    """These pages ask for a secret again, so guesses made on them count towards
    the sign-in limit (an open session must not be a way around it).

    Follow with `_count_failure` if the secret was wrong, `release` if not.
    """
    wait = claim(request, request.user.get_username())
    if wait:
        minutes = math.ceil(wait / 60)
        raise ValidationError(
            f"Too many failed attempts. Try again in {minutes} min.", code="throttled"
        )


def _count_failure(request) -> None:
    user_login_failed.send(
        sender=__name__,
        credentials={"username": request.user.get_username()},
        request=request,
    )


@sensitive_variables()
def _check_password(request, password: str) -> None:
    _claim_try(request)
    if not request.user.check_password(password):
        _count_failure(request)
        raise ValidationError("Wrong password.", code="password_incorrect")
    release(request)


def _password_field(label: str, autocomplete: str) -> forms.CharField:
    return forms.CharField(
        label=label,
        strip=False,
        widget=forms.PasswordInput(
            attrs={
                "class": "form-control",
                "autocomplete": autocomplete,
                "maxlength": config.PASSWORD_MAX_LENGTH,
            }
        ),
    )


class PasswordForm(forms.Form):
    """Asks the signed-in user for their password again."""

    password = _password_field("password", "current-password")

    def __init__(self, request, *args, **kwargs):
        self.request = request
        super().__init__(*args, **kwargs)

    @sensitive_variables()
    def clean_password(self):
        password = self.cleaned_data["password"]
        _check_password(self.request, password)
        return password


class SetupForm(PasswordForm):
    @sensitive_variables()
    def clean_password(self):
        password = super().clean_password()
        try:
            validate_password(password, self.request.user)
        except ValidationError as error:
            raise ValidationError(
                [
                    "This password is weaker than the site now asks for, and it "
                    "would protect your notes. Change it first.",
                    *error.messages,
                ],
                code="password_too_weak",
            ) from None
        return password


class RecoveryForm(PasswordForm):
    """Opens a vault with the recovery code, and takes a new password: the one
    in use may have been chosen by whoever reset it."""

    recovery_code = forms.CharField(
        label="recovery_code",
        max_length=100,
        widget=forms.TextInput(
            attrs={
                "class": "form-control",
                "autocomplete": "off",
                "spellcheck": "false",
            }
        ),
    )
    new_password1 = _password_field("new_password", "new-password")
    new_password2 = _password_field("repeat_new_password", "new-password")

    def __init__(self, request, vault, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.vault = vault
        self.key = None
        show_checklist(self, "new_password1", "new_password2", user=request.user)

    @sensitive_variables()
    def clean_recovery_code(self):
        code = self.cleaned_data["recovery_code"]
        if "password" not in self.cleaned_data:
            return code  # the password comes first: no free guesses at the code
        _claim_try(self.request)
        self.key = self.vault.open_with_code(code)
        if self.key is None:
            _count_failure(self.request)
            raise ValidationError("This recovery code does not open your vault.")
        release(self.request)
        return code

    @sensitive_variables()
    def clean(self):
        data = super().clean()
        new, repeated = data.get("new_password1"), data.get("new_password2")
        if not new:
            return data
        if repeated and new != repeated:
            self.add_error("new_password2", "The two new passwords do not match.")
        if new == data.get("password"):
            self.add_error("new_password1", "Choose a password you were not using.")
            return data
        try:
            validate_password(new, self.request.user)
        except ValidationError as error:
            self.add_error("new_password1", error)
        return data


class PasswordChangeForm(auth_forms.PasswordChangeForm):
    def __init__(self, user, *args, request, **kwargs):
        super().__init__(user, *args, **kwargs)
        self.request = request
        labels = {
            "old_password": "current_password",
            "new_password1": "new_password",
            "new_password2": "repeat_new_password",
        }
        for name, field in self.fields.items():
            field.label = labels[name]
            field.widget.attrs["class"] = "form-control"
        limit_length(self, *labels)
        show_checklist(self, "new_password1", "new_password2", user=user)

    @sensitive_variables()
    def clean_old_password(self):
        _claim_try(self.request)
        try:
            old = super().clean_old_password()
        except ValidationError:
            _count_failure(self.request)
            raise
        release(self.request)
        return old
