class NormalizeApiTrailingSlashMiddleware:
    """
    Ensure /api/v1/... requests without a trailing slash resolve directly to
    Django's trailing-slash URL patterns even for POST/PUT/PATCH/DELETE calls
    proxied through Next.js rewrites (which can strip trailing slashes).
    """

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        path = request.path_info
        if path.startswith("/api/v1/") and not path.endswith("/"):
            request.path_info = f"{path}/"
            if not request.path.endswith("/"):
                request.path = f"{request.path}/"
        return self.get_response(request)
