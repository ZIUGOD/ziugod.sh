"""How many sign-ins may fail before an address has to wait.

Two counts are kept: for one address trying one user name, and for one address
whatever the name. Nothing is counted per name alone, so nobody can lock the
owner of an account out from somewhere else. A count is forgotten once
LOGIN_LOCK_MINUTES pass without a new failure.

A try is counted before the password is checked (`claim`), so tries made at the
same moment cannot all get through, and is given back if it did not fail.
"""

import hashlib
import ipaddress
import logging
import math
import unicodedata
from datetime import timedelta

from django.contrib.auth.signals import user_logged_in, user_login_failed
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from core import config

from .models import LoginFailure

logger = logging.getLogger(__name__)

# Where a request keeps the counts it was charged for a try not yet decided.
_CLAIM = "_login_claim"
# User names are far shorter; this only bounds the work of normalising one.
_NAME_LIMIT = 1_000


def client_address(request) -> str:
    """The visitor's address. Behind TRUSTED_PROXIES proxies it is read from
    X-Forwarded-For, counting from the right: the rest can be forged."""
    if config.TRUSTED_PROXIES:
        header = request.META.get("HTTP_X_FORWARDED_FOR", "")
        hops = [hop.strip() for hop in header.split(",") if hop.strip()]
        if len(hops) >= config.TRUSTED_PROXIES:
            return hops[-config.TRUSTED_PROXIES]
    return request.META.get("REMOTE_ADDR", "")


def network_of(address: str) -> str:
    """What counts as one visitor: an IPv4 address, or an IPv6 network, since a
    single connection is usually given a whole one."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    if ip.version == 4:
        return str(ip)
    if ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    prefix = min(config.LOGIN_IPV6_PREFIX, 128)
    return str(ipaddress.IPv6Network((int(ip), prefix), strict=False))


def _normalised(username: str) -> str:
    """One spelling per account. Django signs in the NFKC form of what is typed,
    so full-width or other look-alike letters must count as the same name."""
    name = unicodedata.normalize("NFKC", username[:_NAME_LIMIT].strip())
    return name.strip().casefold()


def _key(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def _name_key(request, username: str) -> str:
    return _key("name", network_of(client_address(request)), _normalised(username))


def _address_key(request) -> str:
    return _key("address", network_of(client_address(request)))


def _keys(request, username: str) -> dict[str, int]:
    """The counts a sign-in of `username` falls under, with their limits."""
    return {
        _name_key(request, username): config.LOGIN_MAX_FAILURES,
        _address_key(request): config.LOGIN_MAX_FAILURES_PER_ADDRESS,
    }


def _lock_time() -> timedelta:
    return timedelta(minutes=config.LOGIN_LOCK_MINUTES)


def _add_rows(keys, now) -> None:
    LoginFailure.objects.bulk_create(
        [LoginFailure(key=key, last=now) for key in keys], ignore_conflicts=True
    )


def claim(request, username: str) -> int:
    """Count a try about to be made. Returns 0 if it may be made, and otherwise,
    counting nothing, the seconds to wait.

    Settle it afterwards: the sign-in signals do, or `release`.
    """
    if not config.LOGIN_THROTTLE_ENABLED:
        return 0
    limits = _keys(request, username)
    now = timezone.now()
    with transaction.atomic():
        # Writing first makes tries made at the same moment take turns.
        LoginFailure.objects.filter(last__lte=now - _lock_time()).delete()
        rows = LoginFailure.objects.select_for_update().filter(key__in=limits)
        waits = [
            (row.last + _lock_time() - now).total_seconds()
            for row in rows
            if row.count >= limits[row.key]
        ]
        if waits:
            return max(1, math.ceil(max(waits)))
        _add_rows(limits, now)
        LoginFailure.objects.filter(key__in=limits).update(count=F("count") + 1)
    setattr(request, _CLAIM, set(limits))
    return 0


def _take_claim(request) -> set[str]:
    return request.__dict__.pop(_CLAIM, set())


def _give_back(keys) -> None:
    LoginFailure.objects.filter(key__in=keys, count__gt=0).update(count=F("count") - 1)


def release(request) -> None:
    """Give back a claimed try that neither failed nor signed anyone in."""
    claimed = _take_claim(request)
    if claimed:
        _give_back(claimed)


def _record(sender, credentials, request=None, **kwargs):
    if not config.LOGIN_THROTTLE_ENABLED or request is None:
        return
    keys = set(_keys(request, str(credentials.get("username", ""))))
    claimed = _take_claim(request)
    now = timezone.now()
    LoginFailure.objects.filter(last__lte=now - _lock_time()).delete()
    _add_rows(keys, now)
    # A claimed try is counted already.
    LoginFailure.objects.filter(key__in=keys - claimed).update(count=F("count") + 1)
    LoginFailure.objects.filter(key__in=keys).update(last=now)


def _forget(sender, request, user, **kwargs):
    """A good sign-in clears the count of that name. The count of the address
    stays: an account of one's own must not buy more guesses at others."""
    if not config.LOGIN_THROTTLE_ENABLED or request is None:
        return
    name_key = _name_key(request, user.get_username())
    LoginFailure.objects.filter(key=name_key).delete()
    _give_back(_take_claim(request) - {name_key})


def connect():
    user_login_failed.connect(_record, dispatch_uid="login_throttle_record")
    user_logged_in.connect(_forget, dispatch_uid="login_throttle_forget")
