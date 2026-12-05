from .keys import COOKIE, forget_cookie


class VaultMiddleware:
    """Take the notes key cookie away once nobody is signed in: after logging
    out on the site or in the admin, or when the session has ended."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if COOKIE in request.COOKIES and not request.user.is_authenticated:
            forget_cookie(response)
        return response
