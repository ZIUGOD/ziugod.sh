import logging
import math

from django.shortcuts import render
from django.urls import reverse

from core import config

from .throttle import claim, client_address, release

logger = logging.getLogger(__name__)


class LoginThrottleMiddleware:
    """Refuse a sign-in, on the site or in the admin, after too many failures.

    It answers before the password is checked, which is the expensive part.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if not (
            config.LOGIN_THROTTLE_ENABLED
            and request.method == "POST"
            and request.path in (reverse("login"), reverse("admin:login"))
        ):
            return self.get_response(request)

        wait = claim(request, request.POST.get("username", ""))
        if wait:
            logger.warning("Sign-in refused for %s", client_address(request))
            response = render(
                request, "429.html", {"minutes": math.ceil(wait / 60)}, status=429
            )
            response["Retry-After"] = str(wait)
            return response
        try:
            return self.get_response(request)
        finally:
            # Nothing to give back if the password was checked: the signals did.
            release(request)
