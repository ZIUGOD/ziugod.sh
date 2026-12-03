"""Project middleware."""

from django.http import HttpResponse

from core import config


class HealthCheckMiddleware:
    """Answer the load balancer health check before any other middleware.

    Load balancers probe instances by IP, with no valid Host header and over
    plain HTTP. ALLOWED_HOSTS validation and the HTTPS redirect would reject
    those probes, so this middleware must stay first in MIDDLEWARE. It returns
    a constant body and touches neither the database nor the session.
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == config.HEALTHCHECK_PATH:
            return HttpResponse("ok", content_type="text/plain")
        return self.get_response(request)
