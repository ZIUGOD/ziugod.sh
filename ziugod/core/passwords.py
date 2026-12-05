"""Password rules beyond Django's own. The numbers live in core/config.py.

static/core/js/password.js shows the same rules while a password is typed; the
server has the last word, so keep the two in step.
"""

import json
import unicodedata

from django.core.exceptions import ValidationError

from core import config

# Django's own limit for "too similar to your name or e-mail".
MAX_SIMILARITY = 0.7
PERSONAL_ATTRIBUTES = ("username", "first_name", "last_name", "email")


# Unicode categories, so the browser (\p{Ll} and friends) counts the same.
def _is_lowercase(char: str) -> bool:
    return unicodedata.category(char) == "Ll"


def _is_uppercase(char: str) -> bool:
    return unicodedata.category(char) == "Lu"


def _is_digit(char: str) -> bool:
    return unicodedata.category(char) == "Nd"


def _is_symbol(char: str) -> bool:
    """Punctuation and symbols; spaces do not count."""
    return unicodedata.category(char)[0] in "PS"


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


class MaximumLengthValidator:
    """Refuses what the password fields would not take (see `limit_length`)."""

    def __init__(self, max_length=128):
        self.max_length = max_length

    def validate(self, password, user=None):
        if len(password) > self.max_length:
            raise ValidationError(
                f"This password has more than {self.max_length} characters.",
                code="password_too_long",
            )

    def get_help_text(self):
        return f"Your password can have at most {self.max_length} characters."


def limit_length(form, *fields: str) -> None:
    """Keep the browser from taking more than a password may have."""
    for name in fields:
        form.fields[name].widget.attrs["maxlength"] = config.PASSWORD_MAX_LENGTH


class ComplexityValidator:
    """Asks for a minimum of each kind of character and of different ones."""

    def __init__(self, lowercase=0, uppercase=0, digits=0, symbols=0, unique=0):
        kinds = (
            ("lowercase letter", _is_lowercase, lowercase),
            ("uppercase letter", _is_uppercase, uppercase),
            ("digit", _is_digit, digits),
            ("symbol", _is_symbol, symbols),
        )
        self.kinds = [kind for kind in kinds if kind[2] > 0]
        self.unique = unique

    def validate(self, password, user=None):
        errors = [
            ValidationError(
                f"This password needs at least {_count(minimum, name)}.",
                code=f"password_few_{name.split()[0]}",
            )
            for name, matches, minimum in self.kinds
            if sum(map(matches, password)) < minimum
        ]
        if len(set(password)) < self.unique:
            wanted = _count(self.unique, "different character")
            errors.append(
                ValidationError(
                    f"This password needs at least {wanted}.",
                    code="password_few_unique",
                )
            )
        if errors:
            raise ValidationError(errors)

    def get_help_text(self):
        wanted = [_count(minimum, name) for name, _, minimum in self.kinds]
        if self.unique:
            wanted.append(_count(self.unique, "different character"))
        if not wanted:
            return ""
        return f"Your password needs at least: {', '.join(wanted)}."


def show_checklist(form, field: str, confirm: str, user=None, personal_fields=()):
    """Mark a new-password field so password.js lists what it still needs.

    `confirm` names the field that repeats it. What the password must not look
    like comes from `user`, or is read live from the `personal_fields` inputs.
    """
    values = [getattr(user, name, "") for name in PERSONAL_ATTRIBUTES] if user else []
    form.fields[field].widget.attrs["data-password-rules"] = json.dumps(
        {
            "minLength": config.PASSWORD_MIN_LENGTH,
            "lowercase": config.PASSWORD_MIN_LOWERCASE,
            "uppercase": config.PASSWORD_MIN_UPPERCASE,
            "digits": config.PASSWORD_MIN_DIGITS,
            "symbols": config.PASSWORD_MIN_SYMBOLS,
            "unique": config.PASSWORD_MIN_UNIQUE,
            "maxSimilarity": MAX_SIMILARITY,
            "personal": [value for value in values if value],
            "personalFields": list(personal_fields),
            "confirm": form[confirm].auto_id,
        }
    )
