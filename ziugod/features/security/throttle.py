"""How many sign-ins may fail before an address has to wait.

Two counts are kept: for one address trying one user name, and for one address
whatever the name. Nothing is counted per name alone, so nobody can lock the
owner of an account out from somewhere else. A count is forgotten once
LOGIN_LOCK_MINUTES pass without a new failure.
"""

import hashlib
import logging
import math
from datetime import timedelta

from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db.models import F
from django.utils import timezone

from core import config

from .models import LoginFailure

logger = logging.getLogger(__name__)


def client_address(request) -> str:
    """The visitor's address. Behind TRUSTED_PROXIES proxies it is read from
    X-Forwarded-For, counting from the right: the rest can be forged."""
    if config.TRUSTED_PROXIES:
        header = request.META.get("HTTP_X_FORWARDED_FOR", "")
        hops = [hop.strip() for hop in header.split(",") if hop.strip()]
        if len(hops) >= config.TRUSTED_PROXIES:
            return hops[-config.TRUSTED_PROXIES]
    return request.META.get("REMOTE_ADDR", "")


def _key(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _keys(request, username: str) -> dict[str, int]:
    """The counts a sign-in of `username` falls under, with their limits."""
    address = client_address(request)
    name = username.strip().casefold()
    return {
        _key("name", address, name): config.LOGIN_MAX_FAILURES,
        _key("address", address): config.LOGIN_MAX_FAILURES_PER_ADDRESS,
    }


def _lock_time() -> timedelta:
    return timedelta(minutes=config.LOGIN_LOCK_MINUTES)


def seconds_to_wait(request, username: str) -> int:
    """0 if this sign-in may be tried, else how long until it may."""
    limits = _keys(request, username)
    now = timezone.now()
    recent = LoginFailure.objects.filter(key__in=limits, last__gt=now - _lock_time())
    waits = [
        (row.last + _lock_time() - now).total_seconds()
        for row in recent
        if row.count >= limits[row.key]
    ]
    return math.ceil(max(waits)) if waits else 0


def _record(sender, credentials, request=None, **kwargs):
    if not config.LOGIN_THROTTLE_ENABLED or request is None:
        return
    keys = _keys(request, str(credentials.get("username", "")))
    now = timezone.now()
    LoginFailure.objects.filter(last__lte=now - _lock_time()).delete()
    LoginFailure.objects.bulk_create(
        [LoginFailure(key=key, last=now) for key in keys], ignore_conflicts=True
    )
    LoginFailure.objects.filter(key__in=keys).update(count=F("count") + 1, last=now)


def _forget(sender, request, user, **kwargs):
    """A good sign-in clears the count of that name. The count of the address
    stays: an account of one's own must not buy more guesses at others."""
    if not config.LOGIN_THROTTLE_ENABLED or request is None:
        return
    name_key = next(iter(_keys(request, user.get_username())))
    LoginFailure.objects.filter(key=name_key).delete()


def connect():
    user_login_failed.connect(_record, dispatch_uid="login_throttle_record")
    user_logged_in.connect(_forget, dispatch_uid="login_throttle_forget")
