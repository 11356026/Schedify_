from django.utils.cache import add_never_cache_headers


class PrivatePagesMiddleware:
    """Never allow shared-cache or browser re-use of account page responses."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        if not request.path.startswith("/static/") and request.path != "/healthz/":
            add_never_cache_headers(response)
        return response
