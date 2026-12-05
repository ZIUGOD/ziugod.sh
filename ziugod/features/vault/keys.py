"""Where an unlocked notes key lives: only in the owner's browser.

It travels in a cookie, encrypted with a key made from the server's SECRET_KEY
and a random value held in the session. The server stores neither the notes key
nor the cookie, and once the session ends the cookie opens nothing.
"""

import base64
import binascii
import os

from django.conf import settings
from django.views.decorators.debug import sensitive_variables

from . import crypto

COOKIE = "ziugod_vault"
SESSION_VALUE = "vault_salt"


def _context(user) -> str:
    return f"ziugod:cookie:{user.pk}"


@sensitive_variables()
def unlock(request, response, key: bytes) -> None:
    """Hand the notes key to the signed-in user's browser."""
    salt = os.urandom(32)
    request.session[SESSION_VALUE] = base64.b64encode(salt).decode()
    wrapping = crypto.derive_cookie_key(settings.SECRET_KEY, salt)
    token = crypto.encrypt(wrapping, key, _context(request.user))
    session_cookie = request.session.get_expire_at_browser_close()
    response.set_cookie(
        COOKIE,
        base64.urlsafe_b64encode(token).decode(),
        max_age=None if session_cookie else request.session.get_expiry_age(),
        path=settings.SESSION_COOKIE_PATH,
        domain=settings.SESSION_COOKIE_DOMAIN,
        secure=settings.SESSION_COOKIE_SECURE,
        httponly=True,
        samesite="Lax",
    )
    request._notes_key = key


def forget_cookie(response) -> None:
    response.delete_cookie(
        COOKIE,
        path=settings.SESSION_COOKIE_PATH,
        domain=settings.SESSION_COOKIE_DOMAIN,
        samesite="Lax",
    )


def lock(request, response) -> None:
    request.session.pop(SESSION_VALUE, None)
    forget_cookie(response)
    request._notes_key = None


@sensitive_variables()
def current_key(request) -> bytes | None:
    """The notes key of the signed-in user, or None while locked."""
    if not hasattr(request, "_notes_key"):
        request._notes_key = _read(request)
    return request._notes_key


@sensitive_variables()
def _read(request) -> bytes | None:
    token = request.COOKIES.get(COOKIE)
    if not token or not request.user.is_authenticated:
        return None
    salt = request.session.get(SESSION_VALUE)
    if not salt:
        return None
    try:
        wrapping = crypto.derive_cookie_key(settings.SECRET_KEY, base64.b64decode(salt))
        return crypto.decrypt(
            wrapping, base64.urlsafe_b64decode(token), _context(request.user)
        )
    except (crypto.Unreadable, binascii.Error, ValueError):
        return None
