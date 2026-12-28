from django.conf import settings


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


class SecurityHeadersMiddleware:
    """Add modern HTTP defense-in-depth security headers to all responses."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("X-Frame-Options", "DENY")
        response.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if request.path.startswith("/api/v1/"):
            response.setdefault("Cache-Control", "no-store")
            response.setdefault("Pragma", "no-cache")
            response.setdefault(
                "Content-Security-Policy",
                "default-src 'none'; frame-ancestors 'none';",
            )
        elif not getattr(settings, "DEBUG", True):
            response.setdefault(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
                "script-src 'self' 'unsafe-inline'; frame-ancestors 'none';",
            )
        return response
